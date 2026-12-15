# 09 — Security audit

Full security audit per the project brief's "Complete security audit"
section, run 2026-12-15. This is a fresh, independent pass — not a
re-statement of the audit done before the first GitHub push — and it
found one real, previously-undetected issue (below) in addition to
confirming everything already believed to be fine.

## Critical finding: the real `oracle-free` SYS password was committed and pushed

`docs/architecture/environment.md:22` documented the user's actual,
live university-coursework `oracle-free` container's real SYS password
in plaintext (a short, literal value — not reproduced again here, to
avoid adding yet another copy of it to the repo), committed in an
earlier session and already pushed to the public GitHub remote
(`https://github.com/anabkl/OracleResilience.git`). This directly
violates CLAUDE.md rule 7 ("the pre-existing instance's own SYS/SYSTEM
password is never read or stored by this project") — written down once,
apparently while documenting the environment, and never caught by the
pre-push audit from the earlier session.

**Fixed in this repo:** redacted from `environment.md` (this audit's
commit). **Not fixed by that alone:** the value is still present in this
branch's and `main`'s git history and in GitHub's copy of that history —
removing it from the current file does not remove it from history.

**This needs the user's decision, not mine, on two independent points:**
1. **Rotate it.** If `oracle-free`'s SYS password is still the value
   that was exposed, treat it as compromised the same way
   `API_AUTH_PASSWORD` was treated in `06-dashboard.md` — change it to a
   fresh random value.
   This is the standard, low-risk response to an exposed credential and
   doesn't require touching Git history at all.
2. **Whether to scrub Git history.** Removing an already-pushed secret
   from history requires rewriting commits (`git filter-repo` or
   equivalent) and force-pushing over the public `main` branch's history
   — exactly the kind of destructive, hard-to-reverse operation CLAUDE.md
   rule 11 and this project's git safety rules say never to do without
   the user explicitly asking for it. **Not attempted here.** If the
   password is rotated per (1), the exposed old value becomes harmless
   regardless of whether history is ever scrubbed, which is why rotation
   is the more urgent of the two.

## Backend authorization and the predefined job endpoints

Read every file under `backend/app/` for this audit (454 lines total).

- **No generic SQL/shell/Docker/RMAN execution is exposed.**
  `backend/app/jobs.py:49` is the only place the backend ever starts a
  subprocess: `subprocess.run([str(settings.run_backup_job_script),
  run.job_type.value], ...)` — argument-list form (no `shell=True`), and
  `run.job_type.value` can only ever be one of the four `JobType` enum
  members (`jobs.py:24-28`); FastAPI/Pydantic rejects any other value
  with a 422 before `start_job()` is ever called
  (`routers/backups.py:26`). Nothing from a request body ever reaches a
  shell command line or an RMAN/SQL string.
- **Every route requires authentication.** All four routers
  (`overview.py:6`, `backups.py:9`, `storage.py:9`, `dr_lab.py:8`)
  declare `dependencies=[Depends(require_auth)]` at the router level, so
  it is structurally impossible to add a new route to any of them and
  forget the dependency. Only `/api/health` (`main.py:55`) is
  intentionally unauthenticated, and it returns nothing but
  `{"status": "ok"}` — confirmed not to leak anything, and confirmed
  (per `06-dashboard.md`) that the frontend no longer treats it as proof
  of valid stored credentials.
- **No SQL injection surface.** Every query goes through
  `db.py:49` (`fetch_all`) with a parameterized `cur.execute(sql,
  params)`; `git grep` across `backend/app/` for string-interpolated SQL
  (f-strings, `.format()`, `%`) into a query string returned nothing.
- **`security.py:19-20`** compares credentials with
  `secrets.compare_digest`, not `==`, avoiding a timing side-channel on
  the password.
- **`config.py`** requires `resilience_monitor_password` and
  `api_auth_password` with no default — the app fails to start rather
  than silently running with an empty/guessable credential.

## Least-privilege database access — verified live, not just by design

Checked directly against the running `oracle-free` instance (not just
the setup scripts):

| Account | Role | `V$PWFILE_USERS` | `DBA_ROLE_PRIVS` / `DBA_SYS_PRIVS` |
|---|---|---|---|
| `C##RESILIENCE_MONITOR` | Dashboard read-only | SYSDBA=FALSE, SYSBACKUP=FALSE | `SELECT_CATALOG_ROLE` + `CREATE SESSION` only |
| `C##BACKUP_OPERATOR` | RMAN jobs | **SYSBACKUP=TRUE**, SYSDBA=FALSE, SYSOPER=FALSE | `CREATE SESSION` only (SYSBACKUP is a password-file privilege, not a `DBA_SYS_PRIVS` grant) |

Neither account has `SYSDBA`. Confirms CLAUDE.md rule 6 is actually true
in the live database, not just asserted in setup scripts.

## Secrets hygiene — tracked files and `.gitignore`

- `.gitignore` covers `.env`/`.env.*` (with `.env.example` explicitly
  allowed back in), `*.pem`/`*.key`/`wallet/`/`*.p12`, every Oracle/RMAN
  runtime data extension (`*.dbf`/`*.ctl`/`*.rdo`/`*.arc`/`*.bkp`),
  `/backups/`, `fra/`, and log directories.
- `git ls-files` confirms `.env` itself was never tracked; `.env.example`
  contains only `changeme_use_a_strong_random_password` placeholders.
- Scanned the **entire** git history (`git log --all -p`, 21 commits)
  for secret-shaped patterns (`PASSWORD=`/`SECRET=`/`TOKEN=` followed by
  a real-looking value) — found only the `environment.md` issue above
  and the already-known, already-rotated `API_AUTH_PASSWORD` session-
  transcript exposure (`06-dashboard.md`), which was never committed to
  Git at all (transcripts aren't pushed) and is confirmed still rotated:
  the live `API_AUTH_PASSWORD` is a 48-character hex value consistent
  with the documented `openssl rand -hex 24` rotation, checked by length
  and character-class only — its actual value was never read or printed
  during this audit.
- No `.pdf`, wallet file, `.dbf`/backup piece, or sibling-repo content is
  tracked (`git ls-files | grep -iE "wallet|\.pem$|\.key$|\.p12$|\.dbf$"`
  returned nothing but the `manage_credentials.sh` script name, a
  filename match on "credentials", not a leaked credential file).

## Third-party dependencies and licenses

| Package | License | Notes |
|---|---|---|
| `oracledb` | Apache-2.0 | Oracle's own official driver |
| `fastapi`, `pydantic-settings` | MIT | |
| `uvicorn` | BSD-3-Clause | |
| `next`, `react`, `react-dom` | MIT | |
| `tailwindcss`, `@tailwindcss/turbopack` | MIT | |
| `typescript` | Apache-2.0 | |
| `eslint`, `eslint-config-next`, `@types/*` | MIT | |

All direct dependencies (backend `requirements.txt`, frontend
`package.json`) are permissively licensed (MIT/BSD/Apache-2.0). No
GPL/AGPL/copyleft or commercial-license dependency anywhere in the
stack — no license compliance concern for academic submission or
public repo hosting.

## Not re-litigated here (already covered elsewhere)

- Backup-automation locking, retry, checksum, and notification behavior:
  `docs/runbooks/07-cron-validation.md`.
- Oracle account privilege *design* rationale (vs. the live verification
  above): CLAUDE.md rule 6, `docs/decisions/`.
