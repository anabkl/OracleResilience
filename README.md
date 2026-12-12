# OracleResilience

**Design and Automation of an Oracle Database Backup and Recovery Solution Using RMAN**

Master 1 — Information Systems and Artificial Intelligence (SIIA), Université Sultan Moulay Slimane. Oracle Database Administration course, Project 02 of 22.

> Status: core backup-and-recovery engine implemented, tested, and proven — see `docs/requirements/traceability-matrix.md` for the authoritative, per-requirement status. **Done and evidenced:** insurance schema live with a real synthetic dataset (2000 clients / 3000 policies / 1500 claims / 3714 payments, fully audited); ARCHIVELOG + FRA configured; RMAN Level 0/1/archivelog backup, validation, and crosscheck engine; Bash/Python/Cron automation (preflight, retry, SHA-256-verified secondary copy, job history, notifications); all three mandatory DR Lab scenarios (full database recovery, datafile recovery, point-in-time recovery) **executed for real** against an on-demand recovery sandbox, each with measured RTO and verified business-data outcomes — see `docs/runbooks/05-disaster-recovery-lab.md`. **Not yet built:** the FastAPI/Next.js monitoring dashboard (deliberately last, per the project's own dependency order) and Cron is not installed into the system crontab (written, not activated).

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
- `backend/` + `frontend/` — FastAPI + Next.js dashboard (built after the core engine is proven)
- `evidence/` — logs, metrics, screenshots backing every result claimed in the report
- `docs/` — requirements traceability, architecture, benchmark of reference projects, ADRs, runbooks

## Quick start

This project reuses an existing, separately managed `oracle-free` container as its database (see ADR-0003) rather than provisioning its own — so there is no single `docker compose up` that creates a primary database from scratch. For the recovery-sandbox side (the only container this project owns):

```
docker compose --profile recovery up -d db-recovery   # on-demand DR Lab sandbox only
docker compose --profile recovery down                # tear down after a drill
```

See `docs/runbooks/` for the actual, executed procedures (schema setup, RMAN backup engine, automation engine, synthetic data generator, DR Lab) — each runbook documents the real commands run and real output obtained, not a planned procedure.

## Academic context

This is one of 22 possible projects from the course's `Projects.pdf`. Four other local repositories were studied as technical references (not copied) — see `docs/benchmark/` for the comparison matrix, what each one does well, its gaps, and where this project makes an original contribution.

## License

MIT — see `LICENSE`. Reference-repository attributions, where applicable, are recorded in `docs/benchmark/`.
