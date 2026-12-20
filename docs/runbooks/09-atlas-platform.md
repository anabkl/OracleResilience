# Runbook 09 — Atlas Assurance platform (real incidents, no drill buttons)

The project's database serves a (fictional) insurer, **Atlas Assurance**. This
runbook runs the whole "company" on one machine and shows how a real failure is
detected, paged, decided and recovered, with nobody clicking a scenario button.

## Start / stop

```bash
docker compose up -d db-primary
scripts/platform.sh start      # portal, customers, watchdog, alert receiver, ops platform
scripts/platform.sh logs       # live watchdog + WhatsApp windows (Ctrl+C leaves them running)
scripts/platform.sh status
scripts/platform.sh stop
```

| Service | Where | Who uses it |
|---|---|---|
| Customer portal | http://localhost:8080 (demo password `atlas2026`) | customers: sign in, pay a premium, file a claim |
| Simulated customers | `atlas/customers.py` | ~40 real transactions/min through the portal API |
| Watchdog | `scripts/watchdog/watchdog.py` | checks Oracle every 2 s, opens incidents by itself |
| Alert receiver | `scripts/alerting/webhook_receiver.py` | pages the on-call phone on WhatsApp |
| Operations Center | http://localhost:8001/incident/ (admin login from `.env`) | DBA team only |

## Customer portal: what each button does (all real Oracle transactions)

| Page | Button | Effect in Oracle |
|---|---|---|
| Product pages (Car, Home, Health, Life, Travel) | Get my price | POST /api/quote, price computed from the customer's answers |
| Product page | Subscribe | INSERT POLICIES + first PAYMENTS row, one transaction |
| Dashboard / policy | Pay this month | INSERT PAYMENTS (ACTIVE policies only) |
| Policy | Cancel policy | UPDATE POLICIES status CANCELLED |
| Policy / payments | Certificate, Receipt | Printable documents, "Print / Save as PDF" |
| Claims | Submit my claim | INSERT CLAIMS, detail page with a timeline |
| My account | Save changes | UPDATE CLIENTS (phone, address, city, e-mail) |
| Help | Send | INSERT SUPPORT_TICKETS (created on first start) |

Every confirmed write is also written to evidence/atlas/ledger.jsonl, so after a PITR the watchdog lists the payments, claims, policies and tickets that customers must enter again. When the database is down, the portal shows a maintenance banner and disables these buttons.

## What the watchdog checks (every 2 s)

1. **Media**: `ALTER SYSTEM CHECK DATAFILES` from a *new* session, then
   `v$datafile_header.error`. A new session matters: a long-lived server process
   keeps its files open and, on Linux, a deleted file stays readable through an
   open descriptor, so an old session reports a lost file as healthy.
2. **Integrity**: row counts of CLIENTS, POLICIES, CLAIMS, PAYMENTS. The business
   only adds rows, so a drop of ≥ 200 rows (or 0.5 %) in 2 s is a mass DELETE.
3. **Service**: three failed logins in a row = production unreachable.

## Real accidents (type them yourself, in a terminal)

Disk failure (a datafile disappears):
```bash
docker exec oracleresilience-db-primary rm -f /opt/oracle/oradata/FREE/FREEPDB1/tbs_insurance_data01.dbf
```
→ **automatic** (safe case): file OFFLINE, RMAN `RESTORE/RECOVER DATAFILE` as SYSBACKUP,
ONLINE. The rest of the database stays open, no data loss. Customers see a
maintenance banner for a few seconds.

Human error (an employee deletes all claim settlements and commits):
```bash
scripts/watchdog/oops.sh        # opens SQL*Plus as the application user
DELETE FROM payments WHERE payment_type = 'CLAIM_SETTLEMENT';
COMMIT;
```
→ **human decision**: the watchdog finds the exact bad transaction with
Flashback Version Query (XID + commit SCN), proposes a PDB point-in-time recovery
to that SCN and waits. The on-call manager approves by replying **OK** to the
WhatsApp alert (only the `WHATSAPP_TO` numbers are read) **or** by typing
`APPROVE` in the Operations Center. Then: PDB closed, RMAN PITR, OPEN RESETLOGS,
verification, list of customer transactions to re-enter (from the portal ledger),
new Level 0 backup of the new PDB incarnation.

## Evidence

`evidence/incidents/<INC-id>_<kind>/`: `live.jsonl` (event stream), RMAN logs,
`result.json` (MTTD, decision time, RTO, RPO), `customer_transactions_to_reenter.jsonl`.
Summary line per incident in `evidence/metrics/incidents.jsonl`.

## Checks before a demo

```bash
.venv/bin/python3 scripts/alerting/whatsapp.py --replies   # can the bot read the manager's replies?
```
If the WhatsApp gateway stops answering after a WSL restart:
`docker compose --profile whatsapp up -d --force-recreate openwa` (the phone link is kept).
