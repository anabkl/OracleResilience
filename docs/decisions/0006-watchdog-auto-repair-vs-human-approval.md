# ADR-0006 — Watchdog: automatic repair for safe cases, human approval for destructive ones

**Status:** accepted (2026-12-19)

## Context
Drill buttons (ADR-0005) prove that recovery works, but in production nobody
presses "start incident". Failures happen on their own and must be detected,
paged and fixed. The client's targets are RPO 5 min / RTO 15 min.

## Decision
A watchdog service checks Oracle every 2 s (media, integrity, service) and
opens incidents by itself. The action depends on what the fix destroys:

| Failure | Fix | Who decides | Why |
|---|---|---|---|
| Datafile lost | RESTORE/RECOVER DATAFILE online | the watchdog, automatically | complete recovery: nothing is rewound, nothing can be lost |
| Mass DELETE committed | PDB point-in-time recovery | a human (WhatsApp "OK" or typed APPROVE) | PITR rewinds the whole PDB: legitimate work after the SCN is undone |
| Production unreachable | site-disaster runbook | a human | failover is a business decision |

The bad transaction is located with Flashback Version Query (exact XID and commit
SCN) so the rewind is as short as possible, and the customer work to re-enter is
computed from the portal's ledger, not estimated.

## Consequences
- MTTD drops to seconds; RTO for the safe case is fully automatic.
- The human decision time becomes part of the RTO and is measured separately.
- WhatsApp approval relies on an unofficial client (OpenWA): acceptable for the
  academic demo, production would use an official channel (Meta Cloud API, or a
  voice call through an on-call service). The ops platform approval is the fallback.
- The watchdog logs in as SYSDBA through the listener (it is the DBA team's agent,
  like an Enterprise Manager agent); RMAN work runs as SYSBACKUP.
