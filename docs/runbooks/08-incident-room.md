# Runbook 08 — Incident Room (live web console)

The Incident Room is the page an on-call team keeps open during an outage:
`http://localhost:8001/incident/`. The Next.js frontend is exported to static
files (`backend/console/`) and served by the FastAPI backend itself
(`backend/app/routers/live.py` for the live API), so the demo machine needs
Python only: no Node.js, one process, one port.

## Start

```bash
scripts/console.sh          # first run creates backend/.venv; prints URL + login
```
After changing the frontend, rebuild the static files on a machine with Node.js:
`scripts/build_console.sh` (writes `backend/console/`).
Keep the alert receiver open in another terminal
(`.venv/bin/python3 scripts/alerting/webhook_receiver.py`): it delivers the
WhatsApp messages that the console shows on the phone panel.
Sign in with `API_AUTH_USERNAME` / `API_AUTH_PASSWORD` from `.env`.

## What is on screen (all live, nothing simulated)

| Panel | Source |
|---|---|
| Production / Recovery server tiles | `docker inspect` + `select open_mode from v$database` as C##RESILIENCE_MONITOR |
| Recovery pipeline, event log, RTO stopwatch | `evidence/dr-lab/<run>/live.jsonl` written by `dr_lab.py` while it runs |
| Business traffic | the workload ledger of the run (`ledger_*.jsonl`) |
| Oracle alert log | filtered tail of `alert_FREE.log` of the active server (restores, media recovery, OPEN RESETLOGS); expected messages on a restored database are shown as `info:` notes |
| Phone | `evidence/alerts/whatsapp.jsonl` (what the on-call phone received) |
| Separate copy / last backup | `backups/secondary/manifest.json`, `evidence/metrics/job_history.jsonl` |

## Operations (predefined, typed approval)

| Button | Typed approval | Runs |
|---|---|---|
| Scenario B / C / A | `RUN B` / `RUN C` / `RUN A` | `scripts/dr/run_scenario.sh <id>` (fixed argument, one drill at a time, production must be OPEN) |
| Fail back | `FAIL BACK` | `docker compose up -d db-primary`, then the recovery server back to standby |

Destructive operations are never one click: the typed phrase is the "human
decision" step of the on-call process (automatic recovery only for safe cases).
See ADR-0005.
