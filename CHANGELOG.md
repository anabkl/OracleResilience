# Changelog

All notable changes to OracleResilience are recorded here. Format loosely
follows [Keep a Changelog](https://keepachangelog.com/) — dates are when
the work actually happened and was evidenced, not when it was planned.

No version has been tagged yet. `v1.0.0` release notes are drafted in
`docs/release-notes/v1.0.0-draft.md` but the tag itself is created only
after the project owner reviews and merges the open pull request.

## [Unreleased] — on branch `fix/dashboard-auth-and-hardening`

### Fixed
- **Retention logic no longer treats "missing from the RMAN catalog" as
  "safe to delete."** `scripts/backup/retention_secondary.py` was rewritten
  around real `RMAN REPORT OBSOLETE` output, with fail-closed parsing and a
  mandatory fresh re-check before any deletion.
- **Storage coverage queries undercounted real backups** because a
  PDB-scoped session sees fewer `V$BACKUP_PIECE` rows than the CDB root.
  The backend now queries via a dedicated CDB-root connection pool
  (`backend/app/db.py`). See `docs/runbooks/12-uncataloged-pieces-investigation.md`.
- A real controlfile autobackup written directly to Oracle's Fast Recovery
  Area was never being synced to the secondary copy; `sync_secondary.py`
  now scans that location too.
- Cron installer no longer leaves duplicate, unmarked legacy entries on
  re-run; `install_crontab.sh` now migrates them and supports `--preview`.
- `01_create_backup_operator.sh` / `02_create_monitor_user.sh` failed with
  `ORA-01920` on a second run; both are now idempotent.
- `ORACLE_CDB_SID` (dead, unused) renamed to `ORACLE_CDB_SERVICE_NAME`
  (actually read by the backend) in `.env.example`.

### Added
- Real RPO measurement methodology (`scripts/data/measure_rpo.py`):
  precision marker transaction → archivelog job → measured latency,
  plus cron-only vs. all-runs scheduling-gap statistics.
- A concurrency-safe shared pipeline lock (`acquire_pipeline_lock`)
  across every backup/sync/verify/retention script.
- Full Mode-A reproducibility tooling: `make doctor`, `make setup`,
  `make start`/`stop`/`status`/`logs`, `make test`, `make backup-check`,
  `make credentials`, `make clean-help` — see `Makefile` and
  `scripts/setup/`.
- Pinned Python dependency versions (previously `>=` ranges) to what was
  actually installed and verified.
- `docs/runbooks/13-sys-credential-rotation.md`,
  `14-rpo-measurement-methodology.md`, `15-final-status-2026-12-15.md`.

## 2026-12-15 — Dashboard auth, hardening, Cron validation

- Fixed dashboard login (rotated-but-uncommunicated password, not a bug);
  added a secure local credential-recovery script.
- Redesigned the frontend as a dark instrument-panel UI.
- Found and fixed a real RPO gap: archivelog backups now force a redo log
  switch first.
- Ran Level 1 differential/cumulative backups for real for the first time
  (the traceability matrix had wrongly claimed they already were).
- Security audit found and redacted a real exposed SYS password from
  `docs/architecture/environment.md`.
- Full 13-check Playwright E2E suite passed against dev and production
  builds; fixed a `cacheComponents` misconfiguration it caught.

## 2026-12-12 — Core backup/recovery engine + dashboard

- Insurance schema (CLIENTS/POLICIES/CLAIMS/PAYMENTS/TRANSACTION_AUDIT)
  live in `oracle-free`/`FREEPDB1`, seeded with a real synthetic dataset.
- ARCHIVELOG mode + 4 GB FRA configured; `C##BACKUP_OPERATOR` /
  `C##RESILIENCE_MONITOR` least-privilege accounts created and verified.
- RMAN Level 0 / Level 1 differential / Level 1 cumulative / archivelog
  backups each executed for real against `oracle-free`.
- Full backup automation engine: preflight, retry, crosscheck,
  SHA-256-verified secondary sync, job history, notifications.
- All three mandatory DR Lab scenarios (full database recovery, datafile
  recovery, point-in-time recovery) executed for real against the
  on-demand `db-recovery` sandbox, with RTO measured for each.
- FastAPI backend + Next.js dashboard (Overview, Backups, Storage, DR
  Lab) built and verified end-to-end.

## Earlier — project scaffolding

- Week 1: project analysis, design, scaffolding.
- Week 2: Docker Compose environment + insurance schema DDL.
- Architecture pivot (ADR-0003): reuse the existing `oracle-free`
  container instead of provisioning a dedicated primary — avoids
  destroying the user's own coursework data and a second multi-GB image
  pull on a disk-constrained machine.
