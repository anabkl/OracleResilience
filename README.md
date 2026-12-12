# OracleResilience

**Design and Automation of an Oracle Database Backup and Recovery Solution Using RMAN**

Master 1 — Information Systems and Artificial Intelligence (SIIA), Université Sultan Moulay Slimane. Oracle Database Administration course, Project 02 of 22.

> Status: Week 1 (Analysis & Design) in progress. This README will be filled in incrementally as each milestone lands — see `docs/roadmap.md` for the live checklist and `docs/requirements/traceability-matrix.md` for the authoritative requirements this project is graded against.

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

Not yet available — the Docker Compose environment, schema, and RMAN engine are being built in that order (Week 2 of the roadmap). This section will be completed with real, tested instructions once `docker compose up` brings up a working primary database.

## Academic context

This is one of 22 possible projects from the course's `Projects.pdf`. Four other local repositories were studied as technical references (not copied) — see `docs/benchmark/` for the comparison matrix, what each one does well, its gaps, and where this project makes an original contribution.

## License

MIT — see `LICENSE`. Reference-repository attributions, where applicable, are recorded in `docs/benchmark/`.
