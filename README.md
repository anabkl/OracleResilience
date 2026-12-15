# OracleResilience

**Design and Automation of an Oracle Database Backup and Recovery Solution Using RMAN**

Master 1 — Information Systems and Artificial Intelligence (SIIA), Université Sultan Moulay Slimane. Oracle Database Administration course, Project 02 of 22.

> Status: core backup-and-recovery engine **and** the FastAPI/Next.js monitoring dashboard are both implemented, tested, and proven against the real `oracle-free` instance — see `docs/requirements/traceability-matrix.md` for the authoritative, per-requirement status. **Done and evidenced:** insurance schema live with a real synthetic dataset; ARCHIVELOG + FRA configured; RMAN Level 0, Level 1 differential, Level 1 cumulative, and archivelog-only backups each executed for real as genuinely distinct operations (`docs/runbooks/08-rman-dr-final-validation.md`); Bash/Python automation (preflight, locking, retry, SHA-256-verified secondary copy + independent re-verification, job history, real webhook notifications); a real RPO gap found and fixed (the archivelog job now forces a redo log switch before every run); all three mandatory DR Lab scenarios executed for real with both RMAN execution time and total service recovery time measured (`docs/runbooks/05-disaster-recovery-lab.md`, `08-rman-dr-final-validation.md`); the dashboard (Overview/Backups/Storage/DR Lab) built, redesigned, security-audited, and verified end-to-end including a full 13-check Playwright suite against both dev and production builds (`docs/runbooks/06-dashboard.md`, `10-final-e2e-testing.md`); a full security audit (`docs/runbooks/09-security-audit.md`). **Known, honestly-documented limitations:** Cron is written and extensively validated by direct invocation, but not yet verified as an actually-firing unattended schedule — blocked by two machine-side macOS issues (Full Disk Access + a hanging crontab-write), not an application bug (`docs/runbooks/07-cron-validation.md`); the written technical report and defense slides have not yet been started, per the user's explicit instruction to complete validation first.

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
- `scripts/` + `scheduler/` — Bash/Python orchestration and Cron wiring around RMAN
- `backend/` + `frontend/` — FastAPI + Next.js dashboard (built after the core engine was proven, now implemented and E2E-tested — `docs/runbooks/06-dashboard.md`, `10-final-e2e-testing.md`)
- `evidence/` — logs, metrics, screenshots backing every result claimed in the report
- `docs/` — requirements traceability, architecture, benchmark of reference projects, ADRs, runbooks

## Quick start

This project reuses an existing, separately managed `oracle-free` container as its database (see ADR-0003) rather than provisioning its own — so there is no single `docker compose up` that creates a primary database from scratch.

### Fresh-machine setup

```bash
git clone https://github.com/anabkl/OracleResilience.git
cd OracleResilience
cp .env.example .env          # then fill in real values — see "Credentials" below
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && cd ..
cd frontend && npm install && cd ..
```

Requires: Docker Desktop (an already-running `oracle-free` container — this project does not create one, see ADR-0003), Python 3.11+, Node.js 20+, Git. No local Oracle Client/SQLcl install needed on the host — `python-oracledb` runs in thin mode, and RMAN/SQLcl invocations happen inside the container via `docker exec`.

### Starting everything (day-to-day)

```bash
# 1. Oracle must already be running — this project never creates/removes this container
docker start oracle-free

# 2. Backend (from backend/, in its own terminal)
cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8001

# 3. Frontend (from frontend/, in another terminal)
cd frontend && npm run dev
```

### URLs

| What | URL |
|---|---|
| Dashboard | http://localhost:3000 |
| Backend API | http://127.0.0.1:8001 |
| Backend API docs (Swagger) | http://127.0.0.1:8001/docs |
| Backend health check (unauthenticated) | http://127.0.0.1:8001/api/health |

### Credentials

Dashboard login uses `API_AUTH_USERNAME`/`API_AUTH_PASSWORD` from `.env` — never hardcoded, never printed by Claude Code. To view or reset them yourself, in your own terminal (never ask an AI assistant to run `show`/`reset` for you):

```bash
scripts/dashboard/manage_credentials.sh show    # print current username/password
scripts/dashboard/manage_credentials.sh reset   # generate + store a fresh password
```

### Shutting down

```bash
# Ctrl-C the frontend (npm run dev) and backend (uvicorn) terminals
docker stop oracle-free   # only if you're done with the whole course, not just this project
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
- **RMAN retention pruning has not yet been observed firing.** The 7-day recovery-window policy is confirmed live and enforced by `DELETE NOPROMPT OBSOLETE/EXPIRED` after every job, but the project is only a few days old — nothing has actually aged out yet.
- **An exposed credential requires the user's own action.** A security audit found the real `oracle-free` SYS password had been committed to a doc in an earlier session and pushed to GitHub; it's been redacted from the current file, but rotating the password and deciding whether to rewrite Git history are deliberately left to the user — see `docs/runbooks/09-security-audit.md`.
- The written technical report and defense presentation have not been started yet, by explicit instruction, until this validation pass is reviewed.

## Academic context

This is one of 22 possible projects from the course's `Projects.pdf`. Four other local repositories were studied as technical references (not copied) — see `docs/benchmark/` for the comparison matrix, what each one does well, its gaps, and where this project makes an original contribution.

## License

MIT — see `LICENSE`. Reference-repository attributions, where applicable, are recorded in `docs/benchmark/`.
