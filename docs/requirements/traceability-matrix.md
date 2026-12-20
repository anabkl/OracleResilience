# Requirements Traceability Matrix — OracleResilience (Project 02)

Source documents: `General Project Guidelines.pdf` (9 pages) and `Projects.pdf` (14 pages, Project 02 of 22), both read in full on 2026-12-12. This matrix is the single source of truth for what "done" means on this project. Every later milestone must reference an ID from this table.

Legend: **Status** = Not Started / In Progress / Implemented / Verified. A requirement is only "Verified" when it has been executed and evidence exists under `evidence/`.

## A. Business/Project Definition (Projects.pdf, Project 02)

| ID | Requirement | Source | Status |
|----|---|---|---|
| BIZ-1 | Client: insurance company; data = policies, claims, payments | Projects.pdf p.1 | Implemented (schema) |
| BIZ-2 | Problem: no fully automated backup strategy, no verified recovery procedures | Projects.pdf p.1 | Addressed — the automation engine (TS-3/IMPL-4) and all 3 verified recovery scenarios (AC-2/AC-3) are the actual solution to this stated problem |
| BIZ-3 | Mission: design, automate, secure, validate complete Oracle backup/recovery solution with **measurable** recovery objectives | Projects.pdf p.1 | Addressed — RPO/RTO defined before testing (IMPL-2) and measured for real per scenario (AC-4); security audited (GEN-7) |
| BIZ-4 | Mandatory architecture: Oracle (ARCHIVELOG) → RMAN engine → primary backup storage → separate backup copy → recovery environment → verification/reporting | Projects.pdf p.1 | Done — every stage implemented and executed for real, reporting via the FastAPI/Next.js dashboard (docs/runbooks/06-dashboard.md) |
| BIZ-5 | Tools: Oracle DB Free or licensed 19c, RMAN, SQLcl, Bash, Python, Cron, Linux, Git | Projects.pdf p.2 | Decided |

## B. Technical Specifications (Projects.pdf §Project 02)

| ID | Requirement | Status |
|----|---|---|
| TS-1 | Full and incremental backups | Verified — Level 0, Level 1 differential, and Level 1 cumulative each executed for real against oracle-free as genuinely distinct RMAN operations (`rman/backup/`, docs/runbooks/08-rman-dr-final-validation.md). An earlier version of this row claimed Level 1 cumulative/differential were already verified when in fact neither had ever succeeded — only failed Cron attempts existed; corrected 2026-12-15 after actually running both. |
| TS-2 | Archived redo log management | Verified — ARCHIVELOG mode + 4GB FRA enabled on oracle-free; `rman/backup/archivelog_only.rman` now forces `ALTER SYSTEM ARCHIVE LOG CURRENT` before backing up, closing a real RPO gap found during this validation pass (the job previously only backed up logs that had already switched on their own) — see docs/runbooks/08-rman-dr-final-validation.md |
| TS-3 | Automated scheduling | Implemented, scheduling itself confirmed live, execution still blocked — on 2026-12-20 the legacy-line duplication bug was fixed for real (not just `--preview`'d): `install_crontab.sh` was actually run, backing up the prior crontab (`evidence/cron_backups/crontab_20261220T133544Z.bak`) and installing the managed block with `OR_TRIGGERED_BY=cron` now genuinely live. Confirmed via the macOS unified log (`/usr/bin/log show --predicate 'process == "cron"'`) that `cron` *does* wake and attempt the job exactly on its `*/15 * * * *` schedule — this is not a scheduling failure. Every attempt fails identically with `Operation not permitted` (captured live in `evidence/logs/cron_archivelog.log`), the exact signature of macOS Full Disk Access blocking `/usr/sbin/cron` (confirmed via `ps aux` as the exact executable, running under `com.vix.cron.plist`) from executing a script under `~/Desktop`. Root cause, exact fix, and exact verification command: `docs/runbooks/19-cron-fda-root-cause-2026-12-20.md`. **Not marked Verified — BLOCKED on the user granting Full Disk Access to `/usr/sbin/cron` in System Settings, which cannot be done programmatically.** |
| TS-4 | Retention policies | Verified — `CONFIGURE RETENTION POLICY TO RECOVERY WINDOW OF 7 DAYS` confirmed live via `SHOW RETENTION POLICY` (`rman/validation/show_config.rman`), enforced by `DELETE NOPROMPT OBSOLETE/EXPIRED` in `rman/validation/crosscheck_and_cleanup.rman` after every job. An earlier version of `scripts/backup/retention_secondary.py` (secondary-copy cleanup, separate from primary's own RMAN retention above) was CRITICAL-flagged and corrected 2026-12-15: it had treated a catalog-row's absence from a PDB-scoped `V$BACKUP_PIECE` query as proof of obsolescence, which is not a valid inference — investigating it found 31 of 40 originally-flagged pieces were a CONTAINER-visibility bug (fully cataloged, just invisible to that query) and the remaining 9 were real, intact, still-needed backups (proven by an actual isolated restore in db-recovery). Rewritten to use RMAN's own `REPORT OBSOLETE` as the sole deletion authority, fail-closed, with a mandatory fresh-recheck before any delete — currently reports zero obsolete pieces, the correct real answer. Full writeup: docs/runbooks/12-uncataloged-pieces-investigation.md. Primary-side pruning (`DELETE OBSOLETE/EXPIRED` above) itself still hasn't been observed firing on a genuinely aged-out piece — project is only ~3 days old. |
| TS-5 | Backup verification | Verified — `rman/validation/validate_restore.rman` re-run clean against the current full backup chain (L0+L1diff+L1cum+archivelogs), plus real restore+recover+open+business-data verification across all 3 DR Lab scenarios (docs/runbooks/05-disaster-recovery-lab.md, 08-rman-dr-final-validation.md) |
| TS-6 | Error notifications | Verified — `scripts/backup/notify.sh` tested end-to-end against a local test HTTP receiver for both SUCCESS and FAILED paths with real job payloads (docs/runbooks/07-cron-validation.md); graceful no-op confirmed when unconfigured |
| TS-7 | Separate backup storage | Verified — `scripts/backup/sync_secondary.py` (at-copy-time SHA-256 verification; now also scans Oracle's FRA autobackup tree, not just the configured primary path, after a real gap was found and closed 2026-12-15 — a controlfile autobackup written before this project's persisted `CONFIGURE CONTROLFILE AUTOBACKUP FORMAT` was ever set had no secondary copy at all) plus an independent re-verification script `scripts/backup/verify_secondary.py` (re-hashes every on-disk piece against the manifest); latest run: 64/64 pieces verified, 0 mismatches. Coverage is cross-checked against RMAN's *complete* catalog (`CONTAINERS(V$BACKUP_PIECE)` from a CDB-root connection, not a PDB-scoped one — see docs/runbooks/12-uncataloged-pieces-investigation.md) via `GET /api/storage/coverage`. Re-verified 2026-12-20: 72/72 secondary pieces re-hashed clean, 0 mismatches; real RMAN retention cycle (`REPORT OBSOLETE`) correctly identified 25 pieces/2.17 GB as genuinely outside the 7-day recovery window — a real, policy-driven finding, deliberately left undeleted pending explicit approval. |
| TS-8 | Documented restoration procedures | Done — `docs/runbooks/05-disaster-recovery-lab.md`, `08-rman-dr-final-validation.md` |

## C. Implementation Steps (mandated order)

| ID | Step | Status |
|----|---|---|
| IMPL-1 | Assess data loss risks | Done — `docs/architecture/rpo-rto-targets.md` §"Business context" + the forced-log-switch RPO gap found and fixed this session (docs/runbooks/08-rman-dr-final-validation.md) |
| IMPL-2 | Define RPO/RTO targets | Done — `docs/architecture/rpo-rto-targets.md`: RPO ≤15min, RTO ≤60min, 7-day recovery window, each justified against the fictional insurance-client business context, defined before any recovery experiment ran |
| IMPL-3 | Configure RMAN and ARCHIVELOG | Done — ARCHIVELOG+FRA enabled, RMAN persistent config applied, all four backup command files (Level 0, Level 1 differential, Level 1 cumulative, archivelog-only) written and executed against oracle-free |
| IMPL-4 | Automate backups | Done (automation engine) / Not yet live (Cron) — full pipeline (preflight, locking, retry, crosscheck, secondary sync, job history, notification) verified end-to-end for all 4 job types via direct invocation, now also with a shared cross-operation lock (`acquire_pipeline_lock`, see TS-1/retention notes) preventing backup/sync/verify/retention from ever running concurrently; Cron scheduling itself is confirmed live (see TS-3) but every unattended firing is blocked by macOS Full Disk Access on `/usr/sbin/cron` — a single, identified, user-actionable permission grant, not a code defect (docs/runbooks/19-cron-fda-root-cause-2026-12-20.md) |
| IMPL-5 | Simulate datafile loss and recovery incidents | Done — Scenario B, real OS-level datafile deletion + RMAN restore/recover |
| IMPL-6 | Measure recovery performance | Done — RTO measured via V$RMAN_STATUS for all 3 scenarios (46s/6s/37s core RMAN time), plus total service recovery time including recovery-environment startup (~4min/~6s/~37s) distinguished in docs/runbooks/08-rman-dr-final-validation.md |

## D. Acceptance Criteria (Project 02 — the actual grading bar)

| ID | Criterion | Status |
|----|---|---|
| AC-1 | Automated backups complete successfully | Done — `scripts/backup/run_backup_job.sh` executed end-to-end against oracle-free for all 4 job types, including via the dashboard's own authenticated trigger button (docs/runbooks/10-final-e2e-testing.md), with real success evidence (docs/runbooks/03-backup-automation-engine.md) |
| AC-2 | Recovery tests prove usability (not `RESTORE VALIDATE` only — actual restore+recover) | Done — real restore+recover+open+business-data-verify for all 3 scenarios |
| AC-3 | Full, datafile, and point-in-time recovery scenarios are demonstrated | Done — Scenarios A/B/C all executed for real, see `docs/runbooks/05-disaster-recovery-lab.md` |
| AC-4 | Observed RPO/RTO are measured against defined targets | RTO: Done — all 3 scenarios within ≤60min target, both RMAN execution time and total service recovery time (docs/runbooks/08-rman-dr-final-validation.md). RPO: Partially done — `scripts/data/measure_rpo.py` (docs/runbooks/14-rpo-measurement-methodology.md) now measures a real marker-transaction-to-protected latency (~8-9s, 2026-12-15) and real scheduling-gap statistics from job_history.jsonl; the headline "worst-case RPO under live Cron" figure is still null pending Cron's own live verification (see TS-3) — an earlier `rpo_measured_minutes: 15` was the *target* mislabeled as a *measurement* and has been removed. |

## E. Deliverables (Project 02 + General Guidelines §6)

| ID | Deliverable | Status |
|----|---|---|
| DLV-1 | Technical report 25–40 pages (excl. appendices), 16 mandated sections (Guidelines §6 Deliverable 1) | Not Started |
| DLV-2 | Defense presentation, 12–15 slides, 12 mandated topics (Guidelines §6 Deliverable 2) | Not Started |
| DLV-3 | Complete source code/scripts, organized, with execution instructions | Done — README.md has fresh-machine setup, exact startup/shutdown commands, credential setup, and all local URLs; `docs/runbooks/` has the real executed procedure for every component |
| DLV-4 | GitHub/GitLab repo: README, prerequisites, install instructions, diagrams, test scenarios, evidence, report PDF, presentation. No secrets published. | In Progress — README/prerequisites/install/test-scenarios/evidence all present and current; architecture diagrams (GEN-4), report PDF (DLV-1), and presentation (DLV-2) are the remaining gaps. One real secrets-publication issue was found and fixed this session, see GEN-7 |
| DLV-5 | Working technical demonstration covering: main functionality, automation execution, ≥1 realistic business scenario, behavior under a relevant error/incident, results/KPIs | Not Started |

## F. General Guidelines — cross-cutting mandatory rules

| ID | Rule | Source | Status |
|----|---|---|---|
| GEN-1 | Team of two engineering consultants; both must understand/explain full solution | Guidelines §1, §3 | Acknowledged — solo operator for now, docs written so a second student can onboard from CLAUDE.md |
| GEN-2 | Document responsibility distribution within team | Guidelines §3 | Deferred — user to supply real team member names; do not invent them (§17 rule) |
| GEN-3 | Architecture must identify: HW/SW components, role of each, interactions, data/comm flows, security mechanisms, technical dependencies, reliability/maintainability choices | Guidelines §4.1 | In Progress (architecture.md) |
| GEN-4 | Provide overall system architecture diagram + relevant supplementary diagrams | Guidelines §4.1 | Not Started |
| GEN-5 | Functional implementation: must be actually built and demonstrable, not a tutorial install | Guidelines §4.2 | Done — RMAN engine, automation, DR Lab, and dashboard are all real, running, demonstrable software exercised against the real oracle-free database this session, not a tutorial walkthrough |
| GEN-6 | Scripts: structured, readable, documented, organized in directories, git-versioned, tested, reusable, no hardcoded secrets | Guidelines §4.3 | Done — rman/scripts/scheduler/backend/frontend all organized by concern, git-versioned on a feature branch, no hardcoded secrets (verified in the security audit, docs/runbooks/09-security-audit.md), tested via direct invocation across this whole validation pass |
| GEN-7 | Security: least privilege, account/access management, protect sensitive info, separate environments, log important operations, secure credentials, Oracle licensing compliance, test/anonymized data only | Guidelines §4.4 | Verified — least-privilege confirmed live via V$PWFILE_USERS/DBA_ROLE_PRIVS, dependency licenses reviewed (all MIT/BSD/Apache-2.0), full git-history secret scan done. One real finding: the live `oracle-free` SYS password had been committed to `docs/architecture/environment.md` and pushed to this **public** GitHub repo in an earlier session — redacted from the file this session; safe, interactive rotation instructions (no credential read/printed/transmitted by Claude) plus a proposed-but-not-executed git-history remediation plan are in docs/runbooks/13-sys-credential-rotation.md. Rotating the password and running the history scrub remain the user's own action. |
| GEN-8 | Measurable results before testing: define indicators first (RPO, RTO, MTTD, MTTR, success rate, durations, storage, error counts, etc.), then present actual measured results, not unsupported claims | Guidelines §4.5 | Partially done — durations/sizes/success-rate/storage already measured per-job (job_history.jsonl) and per-scenario (dr_lab_results.json); RPO specifically now has a real, documented measurement methodology (docs/runbooks/14-rpo-measurement-methodology.md, `scripts/data/measure_rpo.py`) replacing an earlier target-mislabeled-as-measurement figure. The one number this methodology still can't produce is the live-Cron worst-case RPO, pending TS-3. |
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
| ENV-5 | No Docker socket exposure to frontend/backend; no SYSDBA to frontend; no arbitrary SQL/shell/RMAN command execution via API | Verified — backend/app/jobs.py only ever runs one fixed script path with an enum-validated argument (no shell=True, no raw SQL/RMAN text from any request); C##RESILIENCE_MONITOR and C##BACKUP_OPERATOR both confirmed SYSDBA=FALSE live (docs/runbooks/09-security-audit.md) |

## Traceability note

IDs in this table (e.g. `AC-2`, `TS-5`) should be referenced in commit messages, ADRs, and the final technical report mapping table so an external reviewer (or the professor) can verify every mandatory requirement was actually addressed and where.
