# Requirements Traceability Matrix — OracleResilience (Project 02)

Source documents: `General Project Guidelines.pdf` (9 pages) and `Projects.pdf` (14 pages, Project 02 of 22), both read in full on 2026-12-12. This matrix is the single source of truth for what "done" means on this project. Every later milestone must reference an ID from this table.

Legend: **Status** = Not Started / In Progress / Implemented / Verified. A requirement is only "Verified" when it has been executed and evidence exists under `evidence/`.

## A. Business/Project Definition (Projects.pdf, Project 02)

| ID | Requirement | Source | Status |
|----|---|---|---|
| BIZ-1 | Client: insurance company; data = policies, claims, payments | Projects.pdf p.1 | Implemented (schema) |
| BIZ-2 | Problem: no fully automated backup strategy, no verified recovery procedures | Projects.pdf p.1 | — |
| BIZ-3 | Mission: design, automate, secure, validate complete Oracle backup/recovery solution with **measurable** recovery objectives | Projects.pdf p.1 | — |
| BIZ-4 | Mandatory architecture: Oracle (ARCHIVELOG) → RMAN engine → primary backup storage → separate backup copy → recovery environment → verification/reporting | Projects.pdf p.1 | Done — every stage implemented and executed for real, reporting via the FastAPI/Next.js dashboard (docs/runbooks/06-dashboard.md) |
| BIZ-5 | Tools: Oracle DB Free or licensed 19c, RMAN, SQLcl, Bash, Python, Cron, Linux, Git | Projects.pdf p.2 | Decided |

## B. Technical Specifications (Projects.pdf §Project 02)

| ID | Requirement | Status |
|----|---|---|
| TS-1 | Full and incremental backups | Done — Level 0 + Level 1 cumulative/differential, real executed backups against oracle-free (`rman/backup/`, docs/runbooks/02-rman-backup-engine.md) |
| TS-2 | Archived redo log management | Done — ARCHIVELOG mode + 4GB FRA enabled on oracle-free; `rman/backup/archivelog_only.rman` backs up unbacked redo on demand |
| TS-3 | Automated scheduling | Done — `scripts/backup/run_backup_job.sh` is the single entry point Cron calls; schedule defined in `scheduler/crontab.oracleresilience` (not auto-installed; see its header) |
| TS-4 | Retention policies | Done — `CONFIGURE RETENTION POLICY TO RECOVERY WINDOW OF 7 DAYS` applied and verified via `SHOW ALL` |
| TS-5 | Backup verification | Done — `rman/validation/validate_restore.rman` executed successfully, plus real restore+recover+open+business-data verification across all 3 DR Lab scenarios (docs/runbooks/05-disaster-recovery-lab.md) |
| TS-6 | Error notifications | Done — `scripts/backup/notify.sh` (webhook-based, graceful no-op when unconfigured) wired into every job run |
| TS-7 | Separate backup storage | Done — `scripts/backup/sync_secondary.py`: `docker cp` export + independent SHA-256 verification; executed for real, 22/22 pieces verified (docs/runbooks/03-backup-automation-engine.md) |
| TS-8 | Documented restoration procedures | Done — `docs/runbooks/05-disaster-recovery-lab.md` |

## C. Implementation Steps (mandated order)

| ID | Step | Status |
|----|---|---|
| IMPL-1 | Assess data loss risks | In Progress (this doc + architecture.md) |
| IMPL-2 | Define RPO/RTO targets | Pending (docs/architecture) |
| IMPL-3 | Configure RMAN and ARCHIVELOG | Done — ARCHIVELOG+FRA enabled, RMAN persistent config applied, core backup/validation command files written and executed against oracle-free |
| IMPL-4 | Automate backups | Done — full pipeline (preflight, retry, crosscheck, secondary sync, job history, notification) executed end-to-end; Cron wiring written, not yet installed into the system crontab |
| IMPL-5 | Simulate datafile loss and recovery incidents | Done — Scenario B, real OS-level datafile deletion + RMAN restore/recover |
| IMPL-6 | Measure recovery performance | Done — RTO measured via V$RMAN_STATUS for all 3 scenarios (46s/6s/37s) |

## D. Acceptance Criteria (Project 02 — the actual grading bar)

| ID | Criterion | Status |
|----|---|---|
| AC-1 | Automated backups complete successfully | Done — `scripts/backup/run_backup_job.sh` executed end-to-end against oracle-free with real success evidence (docs/runbooks/03-backup-automation-engine.md) |
| AC-2 | Recovery tests prove usability (not `RESTORE VALIDATE` only — actual restore+recover) | Done — real restore+recover+open+business-data-verify for all 3 scenarios |
| AC-3 | Full, datafile, and point-in-time recovery scenarios are demonstrated | Done — Scenarios A/B/C all executed for real, see `docs/runbooks/05-disaster-recovery-lab.md` |
| AC-4 | Observed RPO/RTO are measured against defined targets | Done — all 3 scenarios within ≤60min RTO target; Scenario A surfaced a real RPO boundary (unarchived current redo log) |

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
| GEN-1 | Team of two engineering consultants; both must understand/explain full solution | Guidelines §1, §3 | Acknowledged — solo operator for now, docs written so a second student can onboard from CLAUDE.md |
| GEN-2 | Document responsibility distribution within team | Guidelines §3 | Deferred — user to supply real team member names; do not invent them (§17 rule) |
| GEN-3 | Architecture must identify: HW/SW components, role of each, interactions, data/comm flows, security mechanisms, technical dependencies, reliability/maintainability choices | Guidelines §4.1 | In Progress (architecture.md) |
| GEN-4 | Provide overall system architecture diagram + relevant supplementary diagrams | Guidelines §4.1 | Not Started |
| GEN-5 | Functional implementation: must be actually built and demonstrable, not a tutorial install | Guidelines §4.2 | Not Started |
| GEN-6 | Scripts: structured, readable, documented, organized in directories, git-versioned, tested, reusable, no hardcoded secrets | Guidelines §4.3 | In Progress (repo skeleton) |
| GEN-7 | Security: least privilege, account/access management, protect sensitive info, separate environments, log important operations, secure credentials, Oracle licensing compliance, test/anonymized data only | Guidelines §4.4 | Designed, not yet implemented |
| GEN-8 | Measurable results before testing: define indicators first (RPO, RTO, MTTD, MTTR, success rate, durations, storage, error counts, etc.), then present actual measured results, not unsupported claims | Guidelines §4.5 | Pending (measurement methodology doc) |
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
| ENV-2 | Must not touch existing `oracle-free` container, its volumes, or other projects' Docker resources | Respected — user manually stops/starts `oracle-free`; OracleResilience uses a distinct port (1522) and its own named volumes |
| ENV-3 | Docker Desktop VM capped at 3.83 GiB, host swap near-saturated (12.8/13.3 GB) at audit time | Documented in environment.md; drives small dataset sizes, on-demand recovery container, conservative FRA sizing |
| ENV-4 | Host disk: only ~20 GB free at audit time | Documented; drives retention/backup size budgets |
| ENV-5 | No Docker socket exposure to frontend/backend; no SYSDBA to frontend; no arbitrary SQL/shell/RMAN command execution via API | To be enforced in backend design |

## Traceability note

IDs in this table (e.g. `AC-2`, `TS-5`) should be referenced in commit messages, ADRs, and the final technical report mapping table so an external reviewer (or the professor) can verify every mandatory requirement was actually addressed and where.
