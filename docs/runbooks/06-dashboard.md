# Runbook 06 — FastAPI backend + Next.js dashboard

## Design

- Backend (`backend/app/`): FastAPI, HTTP Basic auth, read-only Oracle access
  via `C##RESILIENCE_MONITOR` (pure SQL against `V$`/`DBA_` views), plus one
  job-trigger endpoint restricted to four fixed `scripts/backup/run_backup_job.sh`
  arguments. Runs on the host, not in a container — see `backend/README.md`
  for why (Docker-socket rule).
- Frontend (`frontend/`): Next.js 16 App Router, four pages (Overview,
  Backups, Storage, DR Lab), all client components polling the backend with
  HTTP Basic credentials entered once and held in `sessionStorage`.
- DR Lab page is read-only by design: it serves `evidence/metrics/dr_lab_results.json`
  (the real, already-measured results from `05-disaster-recovery-lab.md`,
  structured as JSON) — there is no "run DR Lab" button, matching CLAUDE.md
  rule 8 (destructive recovery operations always require explicit, supervised
  confirmation, never a dashboard click).

## Real bugs hit and fixed while first testing this end-to-end

1. **`C##RESILIENCE_MONITOR` couldn't query `V$DATABASE` from the PDB
   connection** (`ORA-00942`, `SESSION_ROLES` empty despite
   `DBA_ROLE_PRIVS` showing `SELECT_CATALOG_ROLE` granted with
   `DEFAULT_ROLE=YES`). Root cause: for a common (`C##`) user, a role granted
   from `CDB$ROOT` without `CONTAINER=ALL` only applies in the root
   container — it never propagates to `FREEPDB1` sessions. Fixed by
   re-granting both `CREATE SESSION` and `SELECT_CATALOG_ROLE` with
   `CONTAINER=ALL`, and fixed the setup script
   (`scripts/db/setup/02_create_monitor_user.sh`) so future runs get it right
   the first time. A pre-existing bug from an earlier milestone, only
   surfaced now because this was the first time anything actually connected
   as this account to the PDB.

2. **Port 8000 silently routed to the wrong process.** Docker Desktop's
   proxy already had a stale port-forward (`neuralforex-brain`, an unrelated
   container) bound to the IPv6 wildcard on port 8000. Since `localhost`
   resolves to `::1` before `127.0.0.1`, every browser/`curl` request to
   `http://localhost:8000` silently went to Docker's proxy instead of
   uvicorn (bound IPv4-only) — returning a clean 404, not a connection
   error, which made it look like an auth bug at first. Fixed by moving the
   backend to port 8001 and pointing the frontend at `http://127.0.0.1:8001`
   explicitly (not `localhost`), sidestepping the IPv4/IPv6 ambiguity
   entirely rather than just moving the collision to a different port.

3. **Self-inflicted credential exposure during debugging.** A `sed` one-liner
   meant to print only the first character of `API_AUTH_PASSWORD` for
   diagnosis didn't truncate the rest of the line as intended, and most of
   the real password ended up visible in the session transcript. Treated as
   compromised immediately: rotated `API_AUTH_PASSWORD` to a fresh
   `openssl rand -hex 24` value without ever printing the new value, and
   restarted the backend to pick it up. Documented here as a reminder that
   even a "just show me one character" shell command against a secret file
   deserves the same caution as printing the whole thing.

4. **`export const instant = false` broke the build.** Next.js 16's
   "Cache Components" dev diagnostic suggests this for a route that can't be
   statically validated — but it's a Server Component-only route segment
   config; adding it to a `"use client"` page throws
   `Error: Next.js can't recognize the exported "instant" field`. Reverted;
   the original dev-only console warning is harmless for these fully
   dynamic, live-data pages and doesn't affect functionality or production
   builds.

## Verification

Full end-to-end Playwright test (headless Chromium) against both servers
running for real: login → Overview shows live `oracle-free` status (`FREE`,
`READ WRITE`, `ARCHIVELOG`) → Backups page renders real `job_history.jsonl`
entries and the four job-trigger buttons → Storage page shows real
`V$BACKUP_PIECE` totals and the real SHA-256-verified secondary manifest →
DR Lab page shows the three real executed scenarios. All assertions passed
against live data, not mocked responses.
