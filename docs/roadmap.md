# Implementation Roadmap (4-week methodology, General Guidelines §5)

## Week 1 — Analysis and Design (this session + follow-up)
- [x] Read both PDFs in full; build requirements traceability matrix.
- [x] Audit local environment (hardware, Docker, existing containers) non-destructively.
- [ ] Benchmark the 4 reference repos (in progress, async).
- [x] Define proposed RPO/RTO/recovery-window targets and justify them.
- [x] Draft system architecture (components, flows, security).
- [x] Create repo skeleton, CLAUDE.md, project-specific skills.
- [ ] Git init with milestone commit for Week 1 deliverables.

## Week 2 — Core Implementation ("first working version")
- [ ] Docker Compose: primary Oracle Free container (dedicated volume/network/port), on-demand recovery profile.
- [ ] Insurance schema (CLIENTS/POLICIES/CLAIMS/PAYMENTS/TRANSACTION_AUDIT) with constraints, indexes, dedicated tablespaces, least-privilege users.
- [ ] Python synthetic data + transaction generator (configurable size, timestamped unique markers).
- [ ] ARCHIVELOG mode + Fast Recovery Area sized for the ~20 GB disk budget.
- [ ] RMAN command files: full, incremental L0/L1, archivelog backup, controlfile/SPFILE autobackup, retention policy, crosscheck, validate.
- [ ] Bash + Python automation: preflight checks, locking, manifests (SHA-256), secondary-copy sync, retry policy, structured logging, job history.
- [ ] Cron scheduling wired to the automation scripts.
- [ ] Baseline security hardening (least-privilege accounts, no hardcoded secrets, `.env` wiring).

## Week 3 — Integration, Validation, Measurement
- [ ] Scenario A — Full Database Recovery (isolated recovery container).
- [ ] Scenario B — Datafile Recovery.
- [ ] Scenario C — Point-in-Time Recovery.
- [ ] Failure-mode tests: backup failure/notification, invalid destination, integrity failure, secondary-copy recovery, scheduler verification, privilege verification.
- [ ] Python measurement framework: collect actual RPO/RTO/durations/sizes/success rates; export JSON/CSV; compare against targets.
- [ ] FastAPI backend: monitoring endpoints (read-only account), job history, predefined job execution, evidence/log retrieval, auth.
- [ ] Next.js dashboard: Overview, Backup Management, Disaster Recovery Lab, Storage Management, Alerts/Incidents, Reports/Evidence, Architecture — all wired to real backend data, "Not tested" states shown pre-experiment.
- [ ] End-to-end test pass.

## Week 4 — Final Delivery
- [ ] Fix defects found during Week 3.
- [ ] Finish documentation (runbooks, troubleshooting log, limitations, future improvements).
- [ ] Write the 25–40 page technical report (16 mandated sections).
- [ ] Build the 12–15 slide defense presentation.
- [ ] Prepare GitHub repository for submission (only after explicit user approval to publish).
- [ ] Rehearse the 15-minute defense (3 context/arch + 5 live demo + 2 results + 5 Q&A).
- [ ] Final compliance audit against every row of `requirements/traceability-matrix.md`.

## Working principle

Dependencies drive order, not convenience: Docker/Oracle/ARCHIVELOG/RMAN/automation/recovery scenarios are all built and *proven* before the FastAPI/Next.js layer is started, exactly as instructed. The dashboard is only ever a window onto real state — it is built last and never used to fake progress.
