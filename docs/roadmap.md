# Implementation Roadmap (4-week methodology, General Guidelines §5)

## Week 1 — Analysis and Design
- [x] Read both PDFs in full; build requirements traceability matrix.
- [x] Audit local environment (hardware, Docker, existing containers) non-destructively.
- [x] Benchmark the 4 reference repos (`docs/benchmark/comparison-matrix.md`).
- [x] Define proposed RPO/RTO/recovery-window targets and justify them.
- [x] Draft system architecture (components, flows, security).
- [x] Create repo skeleton, CLAUDE.md, project-specific skills.
- [x] Git init with milestone commits throughout.

## Week 2 — Core Implementation ("first working version")
- [x] ~~Docker Compose: primary Oracle Free container~~ — superseded by ADR-0003: reuses the existing `oracle-free` container instead; only `db-recovery` (on-demand recovery profile) is this project's own Compose-managed container.
- [x] Insurance schema (CLIENTS/POLICIES/CLAIMS/PAYMENTS/TRANSACTION_AUDIT) with constraints, indexes, dedicated tablespaces, least-privilege users.
- [x] Python synthetic data + transaction generator (configurable size, timestamped unique markers).
- [x] ARCHIVELOG mode + Fast Recovery Area sized for the ~20 GB disk budget.
- [x] RMAN command files: Level 0, Level 1 differential, Level 1 cumulative, archivelog-only (forces a log switch first), controlfile/SPFILE autobackup, retention policy, crosscheck, validate — all executed for real (`docs/runbooks/08-rman-dr-final-validation.md`).
- [x] Bash + Python automation: preflight checks, locking, manifests (SHA-256) + independent re-verification, secondary-copy sync, retry policy, structured logging, job history.
- [x] Cron scheduling written and extensively validated by direct invocation; **not yet confirmed as a live, firing, unattended schedule** — blocked by two macOS-side issues outside this project's control (`docs/runbooks/07-cron-validation.md`).
- [x] Baseline security hardening (least-privilege accounts verified live, no hardcoded secrets, `.env` wiring) — `docs/runbooks/09-security-audit.md`.

## Week 3 — Integration, Validation, Measurement
- [x] Scenario A — Full Database Recovery (isolated recovery container).
- [x] Scenario B — Datafile Recovery.
- [x] Scenario C — Point-in-Time Recovery.
- [x] Failure-mode tests: backup failure/notification (real webhook delivery verified), invalid destination (oracle-free-unavailable), integrity failure (RESTORE VALIDATE), secondary-copy recovery (checksum re-verification), scheduler verification (overlap lock), privilege verification (SYSDBA=FALSE confirmed live).
- [x] RPO/RTO measurement: real durations/sizes/success rates in `evidence/metrics/`; RMAN execution time vs. total service recovery time distinguished per scenario (`docs/runbooks/08-rman-dr-final-validation.md`).
- [x] FastAPI backend: monitoring endpoints (read-only account), job history, predefined job execution, auth, exception handling distinguishing 401/503/500.
- [x] Next.js dashboard: Overview, Backups, Storage, DR Lab — all wired to real backend data, "Not tested"/empty/error states shown, never fake data.
- [x] End-to-end test pass — 13/13 Playwright checks against both dev and production builds (`docs/runbooks/10-final-e2e-testing.md`).

## Week 4 — Final Delivery
- [x] Fix defects found during validation (RPO log-switch gap, Next config bug, Level 1 backups never actually run, exposed SYS password, scheduling overlap, Nav mobile overflow, WCAG contrast, parity-percentage display).
- [x] Finish documentation (runbooks 01–10, limitations honestly stated in README.md and each runbook, traceability matrix brought current).
- [ ] Write the 25–40 page technical report (16 mandated sections) — explicitly not started yet, per instruction to finish validation first.
- [ ] Build the 12–15 slide defense presentation — not started yet, same reason.
- [x] Prepare GitHub repository for submission — pushed to a dedicated branch (`fix/dashboard-auth-and-hardening`), PR opened targeting `main`, **not merged** — the user reviews and merges personally.
- [ ] Rehearse the 15-minute defense — pending the report/slides above.
- [x] Final compliance audit against every row of `requirements/traceability-matrix.md` — done this session; a small number of rows remain honestly "Not Started"/"In Progress" (diagrams, report, slides, team-member documentation) rather than being marked done prematurely.

## Working principle

Dependencies drive order, not convenience: Docker/Oracle/ARCHIVELOG/RMAN/automation/recovery scenarios were all built and *proven* before the FastAPI/Next.js layer was started, exactly as instructed. The dashboard is only ever a window onto real state — it was built last and is never used to fake progress.
