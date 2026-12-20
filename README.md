# OracleResilience

![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)
![Oracle](https://img.shields.io/badge/Oracle-23ai%20Free-F80000.svg)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)
![Node](https://img.shields.io/badge/Node-20%2B-339933.svg)
![Next.js](https://img.shields.io/badge/Next.js-16-000000.svg)

**Design and Automation of an Oracle Database Backup and Recovery Solution Using RMAN**

These badges describe the tech stack only — there is no CI pipeline yet,
so no "build passing" or "tests passing" badge is shown here. Real test
results are in `docs/requirements/traceability-matrix.md` and the
runbooks under `docs/runbooks/`, not implied by a badge.

Master 1 — Information Systems and Artificial Intelligence (SIIA), Université Sultan Moulay Slimane. Oracle Database Administration course, Project 02 of 22.

New here? → **[QUICKSTART.md](QUICKSTART.md)**. Changes over time → **[CHANGELOG.md](CHANGELOG.md)**. Something broke → **[docs/troubleshooting.md](docs/troubleshooting.md)**.

> Status: core backup-and-recovery engine, the FastAPI/Next.js monitoring dashboard, and a full reproducibility/developer-tooling layer are all implemented, tested, and proven against the real `oracle-free` instance — see `docs/requirements/traceability-matrix.md` for the authoritative, per-requirement status. **Done and evidenced:** insurance schema live with a real synthetic dataset; ARCHIVELOG + FRA configured; RMAN Level 0, Level 1 differential, Level 1 cumulative, and archivelog-only backups each executed for real as genuinely distinct operations (`docs/runbooks/08-rman-dr-final-validation.md`); Bash/Python automation (preflight, locking, retry, SHA-256-verified secondary copy + independent re-verification, job history, real webhook notifications); a real RPO gap found and fixed (the archivelog job now forces a redo log switch before every run), with a real measured methodology (`docs/runbooks/14-rpo-measurement-methodology.md`); all three mandatory DR Lab scenarios executed for real with both RMAN execution time and total service recovery time measured (`docs/runbooks/05-disaster-recovery-lab.md`, `08-rman-dr-final-validation.md`); the dashboard (Overview/Backups/Storage/DR Lab) built, redesigned, security-audited, and verified end-to-end; a `make doctor`/`setup`/`start`/`stop`/`status`/`test`/`backup-check`/`credentials` developer interface, tested end-to-end on this project's own resource-constrained development machine; a second, isolated Mode B (standalone, from-scratch Oracle install) for anyone without an existing `oracle-free` container (`docs/architecture/mode-b-standalone.md`); a real RMAN retention cycle confirmed firing (2.17 GB of genuinely obsolete pieces correctly identified, nothing deleted without explicit approval); multiple security audits (`docs/runbooks/09-security-audit.md`, `16-security-portability-audit-2026-12-20.md`). **Known, honestly-documented limitations:** Cron is written and extensively validated by direct invocation, but not yet verified as an actually-firing unattended schedule — blocked by two machine-side macOS issues (Full Disk Access + a hanging crontab-write), not an application bug (`docs/runbooks/07-cron-validation.md`); a full authenticated browser walkthrough of the dashboard has not been re-run since 2026-12-15 (reading the login credential to drive a fresh one was refused by this session's own permission policy — see `docs/runbooks/17-feature-verification-2026-12-20.md`); the written technical report and defense slides have not yet been started, per the user's explicit instruction to complete validation first.

## What this is

A fictional insurance company (policies, claims, payments) needs a fully automated, verified Oracle backup and recovery strategy with measurable Recovery Point/Time Objectives. This project designs, automates, secures, and validates that solution end-to-end:

```
Oracle Database (ARCHIVELOG) → RMAN backup engine → primary backup storage
  → separate backup copy → recovery environment → verification & reporting
```

RMAN is the actual backup/recovery engine throughout — not Data Pump, not Docker volume snapshots. All recovery claims in this repo are backed by executed, evidenced tests under `evidence/`, never a plan or a mock.

## Prerequisites

- Docker Desktop (tested on Apple Silicon macOS; Docker VM needs ~3+ GiB free)
- Python 3.11+
- Node.js 20+
- Git
- No local Oracle client tools required — RMAN/SQLcl run inside the containers

See `docs/architecture/environment.md` for the exact hardware/software envelope this was built and tested against, including known resource constraints (limited RAM/disk) and how the design works around them.

## Repository layout

See `CLAUDE.md` for the full map and the rules governing this repository (security, safety, non-negotiables). Short version:

- `database/` — insurance schema DDL, tablespaces, users
- `rman/` — RMAN command files only (backup/validation/recovery/config)
- `scripts/` + `scheduler/` — Bash/Python orchestration and Cron wiring around RMAN; `scripts/setup/` specifically holds the `make doctor/setup/start/stop/...` developer-interface scripts
- `backend/` + `frontend/` — FastAPI + Next.js dashboard (built after the core engine was proven, now implemented and E2E-tested — `docs/runbooks/06-dashboard.md`, `10-final-e2e-testing.md`)
- `Makefile` — the developer command interface (`make help` lists everything)
- `evidence/` — logs, metrics, screenshots backing every result claimed in the report
- `docs/` — requirements traceability, architecture, benchmark of reference projects, ADRs, runbooks, troubleshooting, operations (local-state inventory)

## Quick start

Two deployment modes:

- **Mode A** (default): reuse an existing `oracle-free` container (see
  ADR-0003) — how this project has actually been developed and
  validated.
- **Mode B**: a complete, isolated, from-scratch Oracle instance for
  anyone who doesn't already have `oracle-free` — see
  `docs/architecture/mode-b-standalone.md`.

### Fresh-machine setup (Mode A)

```bash
git clone https://github.com/anabkl/OracleResilience.git
cd OracleResilience
make doctor   # checks Docker/Python/Node/disk/memory/ports — read its output
make setup    # idempotent: generates .env, creates accounts, applies schema,
              # configures RMAN, seeds synthetic data, installs dependencies
```

See `QUICKSTART.md` for the full walkthrough, including what each setup
step actually does and why. Requires: Docker Desktop (with an
already-running `oracle-free` container — `make setup` does not create
one; use `scripts/setup/setup_standalone.sh` for Mode B if you don't
have one), Python 3.10+, Node.js 20+, Git. No local Oracle Client/SQLcl
install needed on the host — `python-oracledb` runs in thin mode, and
RMAN/SQLcl invocations happen inside the container via `docker exec`.

### Starting everything (day-to-day)

```bash
make start     # backend (:8001) + frontend (:3000) dev processes
make status    # what's currently running
make test      # real health checks + secondary-copy integrity + typecheck
make stop      # backend + frontend only — oracle-free is never touched
```

`make start`/`make stop` never start, stop, or recreate `oracle-free` or
`db-recovery` — only the app's own two dev processes. See
`make help` for the full command list.

### URLs

| What | URL |
|---|---|
| Dashboard | http://localhost:3000 |
| Backend API | http://127.0.0.1:8001 |
| Backend API docs (Swagger) | http://127.0.0.1:8001/docs |
| Backend health check (unauthenticated) | http://127.0.0.1:8001/api/health |

### Credentials

Dashboard login uses `API_AUTH_USERNAME`/`API_AUTH_PASSWORD` from `.env` — never hardcoded, never printed by Claude Code. `make credentials` reports which credentials are set, and their length, without ever printing a value. To view or reset the actual value yourself, in your own terminal (never ask an AI assistant to run `show`/`reset` for you):

```bash
make credentials                                # which credentials are set (values never shown)
scripts/dashboard/manage_credentials.sh show     # print current username/password
scripts/dashboard/manage_credentials.sh reset    # generate + store a fresh password
```

### Shutting down

```bash
make stop             # backend + frontend only
make db-stop          # also stop oracle-free (non-destructive — data persists in its volume)
```

### Recovery sandbox (the only container this project owns)

```bash
docker compose --profile recovery up -d db-recovery   # on-demand DR Lab sandbox only
docker compose --profile recovery down                # tear down after a drill
```

### Automated backups (Cron)

Written and extensively validated by direct script invocation, but **not yet verified as a live, firing, unattended schedule** on this development machine — see `docs/runbooks/07-cron-validation.md` for the two specific macOS-side blockers (Full Disk Access, a hanging crontab-write) and why they can't be fixed from a script. To install once those are resolved:

```bash
scripts/scheduler/install_crontab.sh            # idempotent — safe to re-run, never duplicates entries
scripts/scheduler/install_crontab.sh --remove   # uninstall, leaves every other crontab entry untouched
```

See `docs/runbooks/` for every other procedure (schema setup, RMAN backup engine, automation engine, synthetic data generator, DR Lab, dashboard, final RMAN/DR validation, security audit, final E2E testing) — each runbook documents the real commands run and real output obtained, not a planned procedure.

## Known limitations

- **Cron is not yet verified as a live, unattended schedule.** Blocked by two macOS-side issues on this development machine — Full Disk Access denying `cron` exec access under `~/Desktop`, and crontab-write operations hanging indefinitely — neither fixable from a script. Every backup job type has been extensively verified by direct invocation instead, which exercises the identical code path. See `docs/runbooks/07-cron-validation.md`.
- **RPO is bounded by the last scheduled archivelog run, not zero.** Anything committed after that run and before a disaster that destroys the redo log media itself (not merely an instance crash) falls outside the ≤15-minute target. Documented in `docs/runbooks/08-rman-dr-final-validation.md` rather than implied away.
- **RMAN retention pruning has been confirmed firing for real** (as of 2026-12-20, `make backup-check`): 25 pieces (2.17 GB) aged outside the 7-day recovery window and were correctly identified via `REPORT OBSOLETE`, cross-checked against the secondary manifest. Nothing has been deleted yet — per this project's own rule, an actual deletion requires an explicit, reviewed `--confirm-candidates` approval, never an automatic one.
- **An exposed credential requires the user's own action.** A security audit found the real `oracle-free` SYS password had been committed to a doc in an earlier session and pushed to GitHub; it's been redacted from the current file, but rotating the password and deciding whether to rewrite Git history are deliberately left to the user — see `docs/runbooks/09-security-audit.md`.
- The written technical report and defense presentation have not been started yet, by explicit instruction, until this validation pass is reviewed.

## Academic context

This is one of 22 possible projects from the course's `Projects.pdf`. Four other local repositories were studied as technical references (not copied) — see `docs/benchmark/` for the comparison matrix, what each one does well, its gaps, and where this project makes an original contribution.

## License

MIT — see `LICENSE`. Reference-repository attributions, where applicable, are recorded in `docs/benchmark/`.
