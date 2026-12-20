# ADR-0005 — Incident Room: drills launched from the console with typed approval

**Status:** accepted (2026-12-19)

## Context
The first dashboard deliberately had no trigger for DR drills (`dr_lab.py`
router): a destructive operation must not be one stray click away. Since then
the drills became fully automated, measured and repeatable (`dr_lab.py`), and
the project needs a realistic operations view: production failing, the
recovery running step by step, the on-call phone being paged.

## Decision
Add `backend/app/routers/live.py` and the `/incident` page:
- read side: container state, database open mode (read-only monitor account),
  the drill's live event file, the workload ledger, the alert log tail, the
  WhatsApp log;
- write side: three predefined drills (B, C, A) and a fail back. Each needs a
  typed phrase (`RUN A`, `FAIL BACK`). The scenario id is checked against a
  fixed set; nothing from the request reaches a shell. One drill at a time;
  production must be OPEN before a drill.

The backend still runs on the host (no Docker socket in a container), as in
the original design.

## Consequences
- The "human decision for destructive actions" rule is now visible in the
  product, not only written in the report.
- The console can be started without the primary (sign-in no longer needs the
  database: `/api/auth/check`).
