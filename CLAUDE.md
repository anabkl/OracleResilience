# CLAUDE.md — OracleResilience

Authoritative project memory for Claude Code sessions. Read this before doing anything else in this repo. Details live in `docs/`; this file is the map and the rulebook, not a duplicate of them.

## What this project is

**OracleResilience** — Design and Automation of an Oracle Database Backup and Recovery Solution Using RMAN. This is **Project 02** of 22 from a Master 1 SIIA (Information Systems & AI) Oracle Database Administration course at Université Sultan Moulay Slimane. Full requirements: `docs/requirements/traceability-matrix.md` (built from the professor's `General Project Guidelines.pdf` and `Projects.pdf`, both at the parent `Oracle_Projet/` level — read-only, never modify them).

Client fiction: an insurance company (CLIENTS/POLICIES/CLAIMS/PAYMENTS) that needs an automated, verified Oracle backup-and-recovery solution with measurable RPO/RTO. Mandatory architecture: **Oracle (ARCHIVELOG) → RMAN engine → primary backup storage → separate backup copy → recovery environment → verification/reporting.** Docker is mandatory. RMAN is the real recovery engine — never substitute Data Pump exports or Docker snapshots for RMAN restore/recover, and never conflate `RESTORE VALIDATE` with an actual executed restore+recover.

## Non-negotiable rules

1. **Never touch the sibling repos** (`OracleShieldBackup/`, `oracle-dba-operations-lab/`, `Oracle-Pulse/`, `oracle-rman-scripts/`) or the professor's PDFs. Read-only references. Check their LICENSE before reusing any snippet; acknowledge in `docs/benchmark/`.
2. **Never touch the user's `oracle-free` container, its image, or Docker volumes belonging to other projects.** See `docs/decisions/0001-coexistence-with-existing-oracle-free-container.md` — the user manually stops/starts `oracle-free` around OracleResilience sessions; Claude never does this without asking, every time.
3. OracleResilience's own Oracle containers run on **non-default ports** (primary: 1522, recovery: 1523) and dedicated named volumes/network, never the default 1521.
4. The **recovery environment is on-demand only** (Compose `recovery` profile) — never started as part of a default `docker compose up`, to respect the ~3.83 GiB Docker VM memory ceiling and ~20 GB free disk documented in `docs/architecture/environment.md`.
5. **No fabricated results.** Dashboard and report numbers come from real Oracle views, RMAN metadata, or executed test evidence under `evidence/`. Before a scenario has actually run, show "Not tested" / "No data available" — never a placeholder success metric.
6. **No SYSDBA to the frontend. No Docker socket in any app container. No generic SQL/shell/RMAN execution exposed via the API** — only predefined, parameterized, authenticated operations. Read-only monitoring account for the dashboard backend; a restricted backup-execution account (SYSBACKUP where available) for RMAN jobs.
7. **No secrets committed.** Config via `.env` (gitignored) + `.env.example` placeholders. No passwords, wallet secrets, tokens, or real backup files in Git.
8. Destructive operations (dropping/resetting the recovery DB, simulating file loss, `RMAN DELETE`, volume removal) always target `db-recovery`, never `db-primary`, and always get explicit confirmation + isolation verification first — in scripts, API, and UI alike.
9. Do not invent team-member names, contributions, or measured results. If something hasn't been tested, say so.
10. Keep `docs/requirements/traceability-matrix.md` current — every milestone should be traceable back to an ID in it.

## Repository map

```
OracleResilience/
  CLAUDE.md                 you are here
  docs/
    requirements/            traceability matrix (source of truth for "done")
    architecture/             architecture.md, environment.md, rpo-rto-targets.md
    benchmark/                reference-repo comparison matrix + license notes
    decisions/                ADRs (numbered, immutable once accepted)
    runbooks/                 recovery runbooks (written as they're proven, not before)
    roadmap.md                4-week plan, checkboxes updated as work lands
  database/                  DDL, tablespaces, users/roles (ddl/, tablespaces/, users/)
  rman/                       backup/, validation/, recovery/, config/ — pure RMAN command files only
  scripts/                   Bash orchestration (preflight/, lib/) — calls RMAN, never embeds RMAN logic
  scheduler/                 cron wiring + Python scheduling glue
  backend/app/               FastAPI — read-only monitoring + predefined job triggers
  frontend/                  Next.js dashboard
  evidence/                  logs/, metrics/, screenshots/ — real execution evidence only
  reports/                   generated backup/recovery reports
  config/                    env-driven configuration, no hardcoded values
  .claude/skills/            project-specific skills (see below)
```

## Technology conventions

- RMAN command files (`.rman`) are separate from Bash/Python orchestration — each independently readable/testable.
- Config (retention days, RPO/RTO targets, dataset size, ports, paths) lives in `config/`, never hardcoded.
- Python: type-hinted, structured logging, no bare `except:`. Bash: defensive patterns (`set -euo pipefail`, trap cleanup, locking) — see the `bash-defensive-patterns` plugin skill already installed at the parent level.
- Oracle image: `gvenzl/oracle-free`, pinned by tag/digest once selected in `docs/decisions/` (ADR-0002) — same image the user already has cached, avoiding a second multi-GB pull.
- Dataset sizes default small (lab-scale) given the ~20 GB disk budget; must stay configurable for the report to discuss scaling.

## Validation methodology (do not skip)

A feature is "done" only when implemented, configured, tested, verified, documented (incl. limitations), reproducible, and backed by preserved evidence — per the brief's Definition of Done. Concretely for this project:
- Backup success ≠ recovery success. Every recovery claim requires an actual restore+recover+open+business-data-verify cycle in `db-recovery`, with logs saved to `evidence/logs/` and metrics to `evidence/metrics/`.
- RPO/RTO are measured with timestamped, uniquely-identifiable transaction markers (see synthetic data generator) and Oracle SCN/timestamp correlation — not estimated.
- Failed experiments are preserved and reported honestly, never silently retried until green and reported as if first-try.

## Working style for this project

- Explain Oracle concepts, key commands, and how to reproduce results manually at each milestone (the user is a Master's student who must defend this individually).
- Code/comments/docs/report/slides: professional English. Conversational explanations to the user: Moroccan Darija mixed with French technical terms, per the user's stated preference.
- Prioritize the dependency order: Docker+Oracle+ARCHIVELOG+RMAN+automation+recovery scenarios all proven before FastAPI/Next.js work begins.

## Current status

See `docs/roadmap.md` for the live checklist. As of repo creation (2026-12-12): Week 1 analysis/design in progress; no Oracle container, schema, or RMAN scripts exist yet.
