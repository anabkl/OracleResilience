# Requirements Traceability Matrix — OracleResilience (Project 02)

Source documents: `General Project Guidelines.pdf` (9 pages) and `Projects.pdf` (14 pages, Project 02 of 22), both read in full on 2026-12-12. This matrix is the single source of truth for what "done" means on this project. Every later milestone must reference an ID from this table.

Legend: **Status** = Not Started / In Progress / Implemented / Verified. A requirement is only "Verified" when it has been executed and evidence exists under `evidence/`.

## A. Business/Project Definition (Projects.pdf, Project 02)

| ID | Requirement | Source | Status |
|----|---|---|---|
| BIZ-1 | Client: insurance company; data = policies, claims, payments | Projects.pdf p.1 | Implemented (schema) |
| BIZ-2 | Problem: no fully automated backup strategy, no verified recovery procedures | Projects.pdf p.1 | Addressed: automated pipeline + verified recovery (DR Lab A/B/C) |
| BIZ-3 | Mission: design, automate, secure, validate complete Oracle backup/recovery solution with **measurable** recovery objectives | Projects.pdf p.1 | Done — MTTD/RTO/RPO measured per run (`evidence/metrics/dr_results.jsonl`) |
| BIZ-4 | Mandatory architecture: Oracle (ARCHIVELOG) → RMAN engine → primary backup storage → separate backup copy → recovery environment → verification/reporting | Projects.pdf p.1 | Done — every stage implemented and executed for real, reporting via the FastAPI/Next.js dashboard (docs/runbooks/06-dashboard.md) |
| BIZ-5 | Tools: Oracle DB Free or licensed 19c, RMAN, SQLcl, Bash, Python, Cron, Linux, Git | Projects.pdf p.2 | Decided |

## B. Technical Specifications (Projects.pdf §Project 02)

| ID | Requirement | Status |
|----|---|---|
| TS-1 | Full and incremental backups | Done — Level 0 + Level 1 cumulative/differential, real executed backups against oracle-free (`rman/backup/`, docs/runbooks/02-rman-backup-engine.md) |
| TS-2 | Archived redo log management | Done — ARCHIVELOG mode + 4GB FRA enabled on oracle-free; `rman/backup/archivelog_only.rman` backs up unbacked redo on demand |
| TS-3 | Automated scheduling | Done — cron installed by `scripts/install_cron.sh`, unattended runs recorded with context=scheduled |
| TS-4 | Retention policies | Done — `CONFIGURE RETENTION POLICY TO RECOVERY WINDOW OF 7 DAYS` applied and verified via `SHOW ALL` |
| TS-5 | Backup verification | Done — `rman/validation/validate_restore.rman` executed successfully, plus real restore+recover+open+business-data verification across all 3 DR Lab scenarios (docs/runbooks/05-disaster-recovery-lab.md) |
| TS-6 | Error notifications | Done — webhook alert on every job and audit; FAILED alerts proven by tests T06–T08 |
| TS-7 | Separate backup storage | Done — `scripts/backup/sync_secondary.py`: `docker cp` export + independent SHA-256 verification; executed for real, 22/22 pieces verified (docs/runbooks/03-backup-automation-engine.md) |
| TS-8 | Documented restoration procedures | Done — `docs/runbooks/05-disaster-recovery-lab.md` |

## C. Implementation Steps (mandated order)

| ID | Step | Status |
|----|---|---|
| IMPL-1 | Assess data loss risks | Done — `docs/architecture/risk-assessment.md` (9 threats, scored, controls, residual risk) |
| IMPL-2 | Define RPO/RTO targets | Done — `docs/architecture/rpo-rto-targets.md` (RPO 15 min, RTO 60 min, window 7 days), defined before testing |
| IMPL-3 | Configure RMAN and ARCHIVELOG | Done — ARCHIVELOG+FRA enabled, RMAN persistent config applied, core backup/validation command files written and executed against oracle-free |
| IMPL-4 | Automate backups | Done — full pipeline (preflight, retry, crosscheck, secondary sync, job history, notification) executed end-to-end; Cron wiring written, not yet installed into the system crontab |
| IMPL-5 | Simulate datafile loss and recovery incidents | Done — automated DR Lab: B datafile loss (online repair), C human error (PDB PITR), A site loss (`docs/runbooks/07-automated-dr-lab.md`) |
| IMPL-6 | Measure recovery performance | Done — MTTD, end-to-end RTO, RMAN time, ledger-based RPO for every run; `scripts/report/build_kpis.py` |

## D. Acceptance Criteria (Project 02 — the actual grading bar)

| ID | Criterion | Status |
|----|---|---|
| AC-1 | Automated backups complete successfully | Done — `scripts/backup/run_backup_job.sh` executed end-to-end against oracle-free with real success evidence (docs/runbooks/03-backup-automation-engine.md) |
| AC-2 | Recovery tests prove usability (not `RESTORE VALIDATE` only — actual restore+recover) | Done — real restore+recover+open+business-data-verify for all 3 scenarios |
| AC-3 | Full, datafile, and point-in-time recovery scenarios are demonstrated | Done — Scenarios A/B/C all executed for real, see `docs/runbooks/05-disaster-recovery-lab.md` |
| AC-4 | Observed RPO/RTO are measured against defined targets | Done — all scenarios within targets (`evidence/metrics/KPI_REPORT.md`) |

## E. Deliverables (Project 02 + General Guidelines §6)

| ID | Deliverable | Status |
|----|---|---|
| DLV-1 | Technical report 25–40 pages (excl. appendices), 16 mandated sections (Guidelines §6 Deliverable 1) | Not Started |
| DLV-2 | Defense presentation, 12–15 slides, 12 mandated topics (Guidelines §6 Deliverable 2) | Not Started |
| DLV-3 | Complete source code/scripts, organized, with execution instructions | In Progress |
| DLV-4 | GitHub/GitLab repo: README, prerequisites, install instructions, diagrams, test scenarios, evidence, report PDF, presentation. No secrets published. | In Progress |
| DLV-5 | Working technical demonstration covering: main functionality, automation execution, ≥1 realistic business scenario, behavior under a relevant error/incident, results/KPIs | Not Started |

## F. General Guidelines — cross-cutting mandatory rules

| ID | Rule | Source | Status |
|----|---|---|---|
| GEN-1 | Team of two; both must understand the full solution | Guidelines §1, §3 | Anas built the MVP; Khalid defends alone (Anas absent) — see `docs/team.md` |
| GEN-2 | Document responsibility distribution within team | Guidelines §3 | Done — `docs/team.md` |
| GEN-3 | Architecture must identify: HW/SW components, role of each, interactions, data/comm flows, security mechanisms, technical dependencies, reliability/maintainability choices | Guidelines §4.1 | In Progress (architecture.md) |
| GEN-4 | Provide overall system architecture diagram + relevant supplementary diagrams | Guidelines §4.1 | Done — `docs/figures/` (architecture, deployment, job pipeline, decision tree, strategy), generated from code |
| GEN-5 | Functional implementation: built and demonstrable | Guidelines §4.2 | Done — one-command bootstrap, 15/15 tests |
| GEN-6 | Scripts: structured, documented, versioned, tested, no hardcoded secrets | Guidelines §4.3 | Done — test T14 checks no secret value appears in any tracked file |
| GEN-7 | Security: least privilege, accounts, secrets, logging, licensing, test data | Guidelines §4.4 | Done — tests T10–T15, risk assessment |
| GEN-8 | Indicators defined before testing, measured results | Guidelines §4.5 | Done — targets first, KPIs from evidence only |
| GEN-9 | 4-week schedule: Wk1 analysis/design/env; Wk2 install/config/dev (first working version); Wk3 integration/testing/incident sim/measurement; Wk4 polish/docs/deliverables/defense | Guidelines §5 | Wk1 in progress |
| GEN-10 | Keep a record of stages, decisions, problems, corrective actions | Guidelines §5 | Tracked via docs/decisions (ADRs) + implementation journal |
| GEN-11 | Project defense: 15 min total (3 context/solution/architecture, 5 live demo, 2 tests/results, 5 Q&A); both members must answer questions | Guidelines §7 | N/A until Week 4 |
| GEN-12 | AI use permitted but team must understand/explain/verify/test all generated code, acknowledge resources, show own contribution, avoid blind reuse of existing projects | Guidelines §8 | Acknowledged; benchmark.md will record what was studied vs. originally contributed |
| GEN-13 | Success criteria: problem understood & explained, architecture justified, working solution meeting main requirements, functionalities demonstrated, reproducible/documented tests, concrete measured results, incidents/challenges analyzed, all deliverables submitted, repo organized, both members can defend decisions | Guidelines §9 | Tracked cumulatively |

## G. Explicit engineering-target guidance (from the user's brief, not the professor PDFs)

These are **proposed targets to justify and test against**, not professor-imposed numbers — the PDFs do not specify numeric RPO/RTO values, only that they must be *defined* and *measured* (TS context + AC-4). Initial proposal, to be justified formally in `docs/architecture/rpo-rto-targets.md`:

- RPO ≤ 15 minutes
- RTO ≤ 60 minutes
- Recovery window: 7 days

## H. Non-functional / safety constraints from this session

| ID | Constraint | Status |
|----|---|---|
| ENV-1 | Must not modify/delete/move existing reference repos or professor PDFs | Respected (read-only access only) |
| ENV-2 | (obsolete since ADR-0004) | Superseded — the project owns all its containers |
| ENV-3 | Docker Desktop VM capped at 3.83 GiB, host swap near-saturated (12.8/13.3 GB) at audit time | Documented in environment.md; drives small dataset sizes, on-demand recovery container, conservative FRA sizing |
| ENV-4 | Host disk: only ~20 GB free at audit time | Documented; drives retention/backup size budgets |
| ENV-5 | No Docker socket exposure to frontend/backend; no SYSDBA to frontend; no arbitrary SQL/shell/RMAN command execution via API | To be enforced in backend design |

## Traceability note

IDs in this table (e.g. `AC-2`, `TS-5`) should be referenced in commit messages, ADRs, and the final technical report mapping table so an external reviewer (or the professor) can verify every mandatory requirement was actually addressed and where.
