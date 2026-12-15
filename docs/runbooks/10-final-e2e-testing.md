# 10 — Final end-to-end application testing

Full E2E pass against the real `oracle-free` database and real dev/prod
servers (never mocked), run 2026-12-15, per the project brief's "Final
end-to-end application testing" section. Credentials were read from
`.env` into a short-lived local tmp file for the test script to use and
deleted immediately after; never printed to any log or transcript.

## Automated Playwright suite (13/13 passed, both dev and production build)

| # | Check | Result |
|---|---|---|
| 1 | Invalid login shows a clear error, stays on the login screen | PASS |
| 2 | Valid login reaches the dashboard | PASS |
| 3 | Overview shows real live DB status (`FREE`, `READ WRITE`) | PASS |
| 4 | Backups page renders real job history | PASS |
| 5 | Authorized job trigger (archivelog) actually runs and shows a result | PASS — real job recorded in `evidence/metrics/job_history.jsonl` both times (dev run `archivelog_20261215T071818Z`, prod-build run `archivelog_20261215T072110Z`) |
| 6 | Storage page shows real primary/secondary data | PASS |
| 7 | DR Lab page shows the real executed scenario results | PASS |
| 8 | Zero console errors across a full authenticated session | PASS (after the `cacheComponents` fix below — was failing before it) |
| 9 | Logout returns to the login screen | PASS |
| 10 | Session is actually cleared (reload after logout still shows login, not stale dashboard) | PASS |
| 11-13 | No horizontal overflow at 1280px/768px/390px | PASS |

Re-ran the identical suite twice: once against `next dev`, once against
a full `next build` + `next start` production server. Identical results
both times.

## Real bug found and fixed during this pass

Checks #8 first failed with a wall of Next.js dev-mode console errors:
*"Could not validate that a segment in your UI has instant navigation...
Dropped segment"* on every single route. Root cause:
`next.config.ts` had `cacheComponents: true` / `partialPrefetching: true`
enabled from early in the project, but every page here is auth-gated and
renders live Oracle data — there is no static/cacheable content for that
feature to ever help with, so it was flagging every route as a false
problem. This was also the direct cause of the `Date.now()`-in-`useRef`
build-breaking bug documented in `06-dashboard.md`. Removed both flags
entirely; re-verified `next build` still passes clean and the console-error
check now passes with zero errors.

## Manual scenario tests (not scriptable as simple Playwright assertions)

- **Backend unreachable:** stopped the backend process, attempted login.
  Result: *"Cannot reach the dashboard API. Is the backend running on
  port 8001?"* — distinct wording from the invalid-credentials case.
  Restarted the backend afterward.
- **Database unreachable, backend up, credentials valid:** stopped
  `oracle-free` (non-destructive, restarted after — CLAUDE.md rule 2),
  attempted login with correct credentials. Result: login succeeds (the
  credential check itself never touches Oracle), dashboard loads with an
  amber banner — *"Signed in, but the Oracle database is currently
  unreachable."* — and the Overview page shows *"Failed to load live
  status: Request to /api/overview/database failed: 503"* with a working
  Retry button, rather than being silently treated as invalid
  credentials. Confirmed `oracle-free` came back fully healthy afterward
  (`READ WRITE`, `ARCHIVELOG`, `OPEN`) via the dashboard's own live
  status.

## What this does not yet cover

Cron-triggered automatic job execution is still blocked by the two
machine-side issues in `07-cron-validation.md` — every job-trigger test
above (and throughout this whole validation pass) was via direct script
invocation or the dashboard's manual trigger button, which exercises the
identical underlying script but not the unattended scheduling path
itself.
