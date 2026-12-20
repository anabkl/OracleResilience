# Security + portability audit — 2026-12-20

A follow-up pass, in addition to the full audit already in
`docs/runbooks/09-security-audit.md` and the retention/storage-specific
fixes in `docs/runbooks/12-uncataloged-pieces-investigation.md` /
`13-sys-credential-rotation.md`. This one focused on what the reproducibility
and Mode-B work surfaced, plus a fresh secrets scan.

## Secrets scan

- `git grep` across all tracked files for password/secret/token/api-key
  patterns followed by a long literal string: **no hits** (every real
  occurrence routes through `os.environ`/`settings.*`, never a literal).
- `git log --all --diff-filter=A --name-only` for ever-committed
  `.env`/`.pem`/`.key`/wallet/`.p12` files: **none found.** The only
  filename-level hits were our own scripts/docs with "credential" in the
  name (`manage_credentials.sh`, `show_credentials.sh`,
  `13-sys-credential-rotation.md`), not actual secret files.
- The one known historical incident (a real SYS password committed to
  `docs/architecture/environment.md`, commit `f4fc27f`, redacted in
  `afa8749`) remains the only confirmed exposure — already documented in
  runbook 13, with a proposed (not executed) `git filter-repo` remediation
  left to the project owner's own judgment, and the repo's public
  visibility confirmed via `gh repo view`.

## API authentication/authorization

- Every router (`overview`, `storage`, `backups`, `dr_lab`) is gated at
  the router level with `dependencies=[Depends(require_auth)]`
  (`backend/app/routers/*.py`) — there is no route that bypasses this
  except the deliberately-public `/api/health` liveness check.
- `require_auth` (`backend/app/security.py`) uses HTTP Basic with
  `secrets.compare_digest` for both username and password — constant-time,
  no timing side channel. Credentials come from `settings.*`
  (`.env`-sourced), with no hardcoded fallback — `pydantic-settings` will
  refuse to start if they're unset.
- CORS (`backend/app/main.py`) is scoped to
  `http://localhost:3000`/`http://127.0.0.1:3000` only — no wildcard
  origin.

## Injection / arbitrary-execution risk

- The only endpoint that triggers a subprocess
  (`POST /api/backups/jobs`, `backend/app/jobs.py`) takes a typed `JobType`
  enum, not a free string — FastAPI rejects anything outside the four
  known values with a 422 before the handler even runs.
- `_execute()` calls `subprocess.run([fixed_script_path, run.job_type.value])`
  — an argument list, not `shell=True`, not string interpolation. Nothing
  from the HTTP request body ever reaches a shell command line.
- No endpoint accepts raw SQL, shell commands, file paths, or RMAN
  syntax from the client.

## Least privilege

- `C##RESILIENCE_MONITOR`: `CREATE SESSION` + `SELECT_CATALOG_ROLE` only
  — read-only, used by the dashboard backend.
- `C##BACKUP_OPERATOR`: `SYSBACKUP` (not `SYSDBA`) — used only by RMAN
  job scripts, never exposed to the API directly.
- Both account-creation scripts
  (`scripts/db/setup/01_create_backup_operator.sh`,
  `02_create_monitor_user.sh`) were made idempotent this session and
  re-verified live against both `oracle-free` (Mode A) and
  `db-standalone` (Mode B) with no privilege drift between the two.

## Licenses

- Repo itself: MIT (`LICENSE`).
- `npm` dependency summary (`license-checker --summary` in `frontend/`):
  293 MIT, 21 Apache-2.0, 14 ISC, plus a handful of BSD/MPL/BlueOak/CC —
  all standard permissive licenses for the Next.js/React ecosystem. The
  one `UNLICENSED` entry is `frontend@0.1.0` itself (this project's own
  `package.json`, correctly marked `"private": true`) — not a real
  third-party risk.
- Sibling-repo license review (OracleShieldBackup, oracle-rman-scripts:
  MIT; oracle-dba-operations-lab, Oracle-Pulse: no real grant) already
  recorded in `docs/benchmark/comparison-matrix.md` — no code has been
  copied from any of them.

## `.gitignore` completeness

Reviewed in full: `.env`/`.env.*` (with `!.env.example`), key/cert/wallet
patterns, Oracle/RMAN runtime data, Python/Node build artifacts,
`.DS_Store`, editor directories, `.claude/settings.local.json`,
screenshots (with a `.gitkeep` exception), and — added this session —
`.run/` (service PID files + dev logs, never meant to survive a clone).
No gap found.

## Not independently re-verified this round

An authenticated, browser-driven walkthrough of the dashboard's login
flow was not re-attempted this session — reading `.env` to extract the
dashboard's own HTTP Basic Auth credential to drive a Playwright test was
refused by this session's own permission policy (the same thing happened
in the prior audit round; see `docs/runbooks/15-final-status-2026-12-15.md`).
The already-completed 13-check Playwright E2E suite
(`docs/runbooks/10-final-e2e-testing.md`) remains the most recent
end-to-end UI verification; it has not been invalidated by anything
found this session.
