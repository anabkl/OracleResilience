# CLAUDE.md — OracleResilience

Authoritative project memory for Claude Code sessions. Read this before doing anything else in this repo. Details live in `docs/`; this file is the map and the rulebook, not a duplicate of them.

## What this project is

**OracleResilience** — Design and Automation of an Oracle Database Backup and Recovery Solution Using RMAN. This is **Project 02** of 22 from a Master 1 SIIA (Information Systems & AI) Oracle Database Administration course at Université Sultan Moulay Slimane. Full requirements: `docs/requirements/traceability-matrix.md` (built from the professor's `General Project Guidelines.pdf` and `Projects.pdf`, both at the parent `Oracle_Projet/` level — read-only, never modify them).

Client fiction: an insurance company (CLIENTS/POLICIES/CLAIMS/PAYMENTS) that needs an automated, verified Oracle backup-and-recovery solution with measurable RPO/RTO. Mandatory architecture: **Oracle (ARCHIVELOG) → RMAN engine → primary backup storage → separate backup copy → recovery environment → verification/reporting.** Docker is mandatory. RMAN is the real recovery engine — never substitute Data Pump exports or Docker snapshots for RMAN restore/recover, and never conflate `RESTORE VALIDATE` with an actual executed restore+recover.

## Non-negotiable rules

1. **Never touch the sibling repos** (`OracleShieldBackup/`, `oracle-dba-operations-lab/`, `Oracle-Pulse/`, `oracle-rman-scripts/`) or the professor's PDFs. Read-only references. Check their LICENSE before reusing any snippet; acknowledge in `docs/benchmark/`.
2. **As of ADR-0003, this project reuses the user's existing `oracle-free` container directly** (their university coursework finished; they explicitly authorized this pivot) — it is the project's actual database, not a separate thing to avoid. It has **no bind-mounted volumes**; never attempt to recreate it (would risk destroying coursework data: `HR`, `LAB_OWNER`, `LAB_READER`, `TESTUSER`, `PDBADMIN` — all must stay untouched). All setup happens via `docker exec`/`docker cp` against the running container. `oracle-free` may be stopped/restarted autonomously for DR Lab resource management (non-destructive), but never removed, and no pre-existing object in it is ever dropped/altered.
3. The only Oracle container this project creates itself is `db-recovery`, bound to host port **1523**, with its own dedicated named volume/network.
4. The **recovery environment is on-demand only** (Compose `recovery` profile) — never started as part of a default `docker compose up`, to respect the ~3.83 GiB Docker VM memory ceiling and ~20 GB free disk documented in `docs/architecture/environment.md`.
5. **No fabricated results.** Dashboard and report numbers come from real Oracle views, RMAN metadata, or executed test evidence under `evidence/`. Before a scenario has actually run, show "Not tested" / "No data available" — never a placeholder success metric.
6. **No SYSDBA to the frontend. No Docker socket in any app container. No generic SQL/shell/RMAN execution exposed via the API** — only predefined, parameterized, authenticated operations. Read-only monitoring account (`C##RESILIENCE_MONITOR`) for the dashboard backend; a restricted backup-execution account (`C##BACKUP_OPERATOR`, SYSBACKUP) for RMAN jobs.
7. **No secrets committed.** Config via `.env` (gitignored) + `.env.example` placeholders. No passwords, wallet secrets, tokens, or real backup files in Git. The pre-existing instance's own SYS/SYSTEM password is never read or stored by this project — all admin setup uses OS-authenticated `docker exec ... sqlplus / as sysdba`.
8. Destructive operations (simulating file loss, `RMAN DELETE`, forced `RESETLOGS`, volume removal) always target the isolated `db-recovery` container, never the live `oracle-free`, and always get explicit confirmation + isolation verification first — in scripts, API, and UI alike.
9. Do not invent team-member names, contributions, or measured results. If something hasn't been tested, say so.
10. Keep `docs/requirements/traceability-matrix.md` current — every milestone should be traceable back to an ID in it.
11. **Git workflow (overrides any earlier instruction to push straight to `main`):** the user is the only person who approves and merges into `main`. Every milestone gets its own feature/fix branch, security-audited, then pushed to that branch — never to `main` directly, never force-pushed, never rewriting existing history. Open a GitHub Pull Request targeting `main` and stop there: never merge it, never enable auto-merge. The user reviews and merges personally. Use the user's own configured Git author identity (never change `user.name`/`user.email`). Attribution is disabled via `.claude/settings.json` (`attribution.commit`/`attribution.pr` set to `""`, `attribution.sessionUrl: false`) — no Claude/Anthropic co-author trailer or generated-with footer in commits or PR bodies. AI-assisted development is still acknowledged transparently in the academic documentation (`docs/`, the technical report) — this rule is about Git trailers, not about hiding that AI assistance was used.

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
- Python: type-hinted, structured logging, no bare `except:`. Runs from a project-local venv (`python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`), never system Python — `python-oracledb` in thin mode connects to `oracle-free`'s exposed port from the host, no Oracle Client install needed. Bash: defensive patterns (`set -euo pipefail`, trap cleanup, locking) — see the `bash-defensive-patterns` plugin skill already installed at the parent level.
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

See `docs/roadmap.md` for the live checklist. As of 2026-12-12: the insurance schema (CLIENTS/POLICIES/CLAIMS/PAYMENTS/TRANSACTION_AUDIT) is live inside `oracle-free`/`FREEPDB1` and seeded with a real synthetic dataset (2000 clients/3000 policies/1500 claims/3714 payments, 10214 matched TRANSACTION_AUDIT rows — `scripts/data/generate_synthetic_data.py`), ARCHIVELOG mode and a 4 GB FRA are configured, and the `C##BACKUP_OPERATOR`/`C##RESILIENCE_MONITOR` accounts exist with verified least-privilege scoping. RMAN's persistent configuration plus the Level 0/Level 1/archivelog-only backup and validation/crosscheck command files (`rman/`) are written and executed for real against `oracle-free`. The full backup automation engine (`scripts/backup/run_backup_job.sh`: preflight, retry, crosscheck, SHA-256-verified secondary sync, job history, notification) has also run end-to-end successfully (see `docs/runbooks/02-rman-backup-engine.md` and `03-backup-automation-engine.md`); Cron wiring is written (`scheduler/crontab.oracleresilience`) but not installed into the system crontab. `scripts/data/insert_marker.py` provides the precise single-transaction SCN marker used for RPO measurement (`docs/runbooks/04-synthetic-data-generator.md`). See `docs/decisions/0003-reuse-existing-oracle-free-instance.md` for the architecture pivot away from a dedicated `db-primary` container. **All three mandatory DR Lab scenarios have now been executed for real** against the on-demand `db-recovery` sandbox and documented in `docs/runbooks/05-disaster-recovery-lab.md`: Scenario A (full database recovery, 46s core RTO, surfaced a real RPO boundary around the then-current unarchived redo log), Scenario B (datafile recovery via OS-level simulated disk loss, 6s RTO, rest of DB stayed online), Scenario C (point-in-time recovery to an exact SCN, verified by a real accidentally-deleted business row coming back while post-marker "bad" rows were correctly discarded, 37s RTO). `oracle-free` was stopped/restarted around the drill (non-destructive, per rule 2) and confirmed unchanged afterward. The repo is synced to GitHub (`https://github.com/anabkl/OracleResilience.git`, security-audited before the first push — no secrets/PDFs/sibling repos/large binaries in tracked files or history). **The FastAPI/Next.js dashboard is built and verified end-to-end** (`backend/app/`, `frontend/`): Overview (live DB/PDB/FRA/tablespace status), Backups (real job history + four fixed, predefined job-trigger endpoints — never generic RMAN/shell execution), Storage (real `V$BACKUP_PIECE` totals + SHA-256-verified secondary manifest), and DR Lab (serves the real, already-executed Scenario A/B/C results — deliberately no re-trigger button, per rule 8). Verified with a headless-browser Playwright test against both servers running for real, not mocked. See `docs/runbooks/06-dashboard.md` for the design and three real bugs hit and fixed (a `CONTAINER=ALL` role-scoping gap in the monitor account, a stale Docker port-forward silently intercepting `localhost:8000`, and a credential exposed and immediately rotated during debugging).

**As of 2026-12-15, a full validation/hardening milestone landed on branch `fix/dashboard-auth-and-hardening`** (PR targeting `main`, not yet merged — see the PR for the complete writeup): dashboard auth was fixed (the login failure was a rotated-but-uncommunicated password, not a bug) and a secure local credential-recovery script added; the frontend was redesigned as a dark instrument-panel UI (`docs/runbooks/06-dashboard.md`); the reported hydration warning was confirmed as browser-extension interference, not an app bug, and later caught firing live during this same session's testing; Cron/backup automation was extensively validated by direct invocation — a real RPO gap was found and fixed (archivelog backups now force a redo log switch first) and Level 1 differential/cumulative backups were run for real for the first time (the traceability matrix had wrongly claimed they already were); a fresh security audit found and redacted a real exposed SYS password from `docs/architecture/environment.md` (rotating it and any Git-history scrub are the user's own call, not done automatically); a full 13-check E2E Playwright suite passed against both dev and production builds, which also caught and fixed a `cacheComponents` misconfiguration. **Still pending:** Cron is written and validated but not yet confirmed as a live, unattended, firing schedule — blocked by two macOS-side issues (Full Disk Access, a hanging crontab-write) that only the user can resolve, documented in `docs/runbooks/07-cron-validation.md`; architecture diagrams; the written technical report/defense slides (explicitly not started yet, per the user's instruction).
