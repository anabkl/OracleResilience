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

## Hydration warning investigation (`bis_skin_checked`, `bis_register`, `__processed_<uuid>__`)

Reported symptom: Next.js logging a server/client attribute mismatch
naming these three attributes on form elements, only in the user's regular
browser session.

Investigation:
- None of these attribute names appear anywhere in this repo's source
  (`grep -rn` across `app/`, `components/`, `lib/` — no matches), and
  nothing in the codebase sets `suppressHydrationWarning`.
- Every automated Playwright run in this project (dozens, across dev and
  production builds, headless Chromium with zero extensions installed)
  captured full console/`pageerror` output and never once reproduced this
  warning — including a dedicated rerun specifically checking for console
  errors after a full login flow against the production build.
- `bis_skin_checked`/`bis_register` are a long-documented signature of the
  Bitdefender browser-security extension (TrafficLight/"Online Security"),
  which scans and tags DOM elements — particularly form inputs — for
  phishing/malware checks before React can hydrate them, causing exactly
  this class of attribute-mismatch warning. `__processed_<uuid>__` with a
  random per-install UUID matches the same pattern from a different class
  of content-scanning/privacy extension (several use a randomized
  attribute name specifically to resist fingerprinting of the extension
  itself).
- Conclusion: browser-extension interference on the reporting browser
  profile, not an application bug. Reproduce by opening the dashboard in
  the same browser's normal profile (extensions enabled) vs. a fresh
  profile/incognito window with extensions disabled — the warning should
  disappear in the latter.
- Not suppressed: suppressing it would also hide a genuine future
  hydration bug. Left as-is; harmless and dev-only in the one case where
  the responsible extension is actually installed.

While specifically checking a production build during this investigation,
a real, unrelated bug was found and fixed: `AuthGate.tsx` initialized a
`useRef` with `Date.now()`, which Next.js 16's Cache Components prerender
step rejects outright ("Next.js encountered the unstable value `Date.now()`
in a Client Component") — `next build` failed completely, dev mode never
surfaced it. Fixed by initializing the ref to `0` and setting the real
timestamp inside a `useEffect` (client-only), per Next's own suggested fix.
Verified both `next build` and a full login flow against `next start`
(production mode) afterward — zero console errors, identical behavior to
dev mode.

**Real-time confirmation, 2026-12-15:** restarting the dev server during
final E2E testing (to pick up a `next.config.ts` change — see below) made
this exact warning fire in the server's own terminal log, with a
`bis_register` attribute value decoding to a real browser extension ID
string. The timing — immediately after the dev server (and its HMR
websocket) restarted — points to an already-open tab in the reporting
browser's normal profile reconnecting and re-rendering, not the
fresh, extension-free headless Chromium this session's own Playwright
tests were using at that moment. Caught live rather than only inferred
from non-reproduction; the conclusion above stands.

**User-runnable confirmation (added 2026-12-15, in response to the user
still seeing this in their normal Chrome):** the investigation above is
inference from logs and a different (extension-free, headless) browser,
not something done in the user's own browser. Here is a concrete,
2-minute test the user can run themselves to confirm it independently:

1. Open a Chrome **Incognito window** (`Cmd+Shift+N`) with extensions
   disabled by default, or: go to `chrome://extensions`, note which
   security/privacy extensions are enabled (anything scanning pages —
   ad blockers, "Online Security"/TrafficLight-style tools, privacy
   scanners), and toggle them off temporarily.
2. Load the dashboard in that window/profile and open DevTools
   (`Cmd+Option+J`) → Console, before the page finishes loading.
3. Compare:
   - **Warning still appears**, with the same three attributes, even
     with every extension off → that would mean this is a genuine
     app-side hydration bug, not extension interference, and should be
     re-opened as a real finding (re-run `grep -rn "bis_skin_checked\|bis_register\|__processed_" frontend/` to check nothing new was added, and report back).
   - **Warning disappears** in Incognito/extensions-off → confirms the
     investigation's conclusion: it's one of the enabled extensions
     tagging the login form's inputs before React hydrates them. Safe
     to ignore; re-enable extensions normally afterward.
4. If narrowing down *which* extension matters, re-enable them one at a
   time in a normal (non-incognito) window and reload between each —
   the warning will reappear the moment the responsible one is back on.

**Also found during this same final testing pass:** `cacheComponents:
true` / `partialPrefetching: true` in `next.config.ts` (the feature
responsible for the `Date.now()` restriction above) was flagging every
single route as a dev-mode "dropped segment: could not validate instant
navigation" console error, surfaced by a Playwright console-error check
that earlier manual testing hadn't specifically asserted on. Every page
in this app is auth-gated and shows live Oracle data — there is no
static/cacheable content anywhere for Cache Components to actually help
with — so this was a feature mismatch, not a real bug. Removed both
flags from `next.config.ts` entirely; re-verified zero console errors
across a full authenticated session afterward, and `next build` still
passes clean.

## Verification

Full end-to-end Playwright test (headless Chromium) against both servers
running for real: login → Overview shows live `oracle-free` status (`FREE`,
`READ WRITE`, `ARCHIVELOG`) → Backups page renders real `job_history.jsonl`
entries and the four job-trigger buttons → Storage page shows real
`V$BACKUP_PIECE` totals and the real SHA-256-verified secondary manifest →
DR Lab page shows the three real executed scenarios. All assertions passed
against live data, not mocked responses.
