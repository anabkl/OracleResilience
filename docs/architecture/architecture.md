# System Architecture — OracleResilience

## 1. Mandatory architecture (per Project 02 specification)

```
Oracle Database (ARCHIVELOG)
        │
        ▼
   RMAN backup engine  ──────────────┐
        │                            │
        ▼                            │ (orchestration: Bash + Python + Cron)
Primary backup storage (volume)      │
        │                            │
        ▼                            │
Separate backup copy (2nd volume,    │
lab-simulated secondary location)    │
        │                            │
        ▼                            │
Isolated recovery environment ◄──────┘  (started on demand only)
        │
        ▼
Verification and reporting (Python measurement framework → FastAPI → Next.js dashboard)
```

Every arrow above is a real, executed data flow in this project — not a diagram aspiration. RMAN is the actual restore/recovery engine (never replaced by Data Pump or Docker volume snapshots, per the brief).

## 2. Component inventory

| Component | Role | Technology |
|---|---|---|
| `db-primary` | Primary Oracle instance, ARCHIVELOG mode, hosts insurance schema | gvenzl/oracle-free (pinned digest), port 1522 |
| `db-recovery` | Isolated recovery sandbox, **not started by default** (`--profile recovery`), used only for DR Lab scenarios A/B/C | Same image, separate volume/network, port 1523 |
| RMAN command files | Backup/restore/recovery/validation logic, pure RMAN syntax | `rman/backup/*.rman`, `rman/recovery/*.rman`, `rman/validation/*.rman` |
| Orchestration scripts | Preflight checks, locking, retries, manifests, logging — call RMAN, never embed SQL/RMAN logic themselves | Bash (`scripts/`) + Python (`scheduler/`) |
| Scheduler | Cron-driven automated backup execution | Host or sidecar cron calling `scripts/run_backup.sh` |
| Primary backup volume | Durable backup storage, RMAN backup sets + autobackups | Docker named volume `oracleresilience_backup_primary` |
| Secondary backup copy | Independent copy target — lab simulation of an off-host location | Docker named volume `oracleresilience_backup_secondary`, synced via checksum-verified copy, **documented as same-disk simulation, not real DR** |
| Measurement framework | Collects actual backup/recovery metrics, exports JSON/CSV | Python (`scripts/lib/measurement.py`) |
| FastAPI backend | Read-only Oracle monitoring + predefined job triggers + evidence APIs | `backend/app/` |
| Next.js frontend | Dashboard: Overview, Backup Mgmt, DR Lab, Storage, Alerts, Reports, Architecture | `frontend/` |
| Evidence store | Logs, metrics, screenshots backing every claim in the report | `evidence/` |

## 3. Security mechanisms (General Guidelines §4.4)

- Least privilege: a dedicated restricted administrative account (SYSBACKUP where supported by Oracle Free's edition features) runs RMAN; a separate read-only monitoring account (`SELECT` on `V$` views only) backs the FastAPI backend. No SYSDBA credential is ever given to the frontend or exposed through any API.
- No Docker socket mount into frontend or backend containers.
- No generic/arbitrary SQL, shell, or RMAN command execution exposed through the API — only a fixed set of predefined, parameterized, authenticated operations (start backup job X, fetch job Y status, etc.).
- Secrets via `.env` (gitignored) + `.env.example` placeholders only; no credentials in Git history, RMAN scripts, or committed logs.
- Destructive recovery operations in the UI require explicit confirmation + verified isolation of the target environment (the UI will refuse to point a destructive recovery action at `db-primary`; it only operates against `db-recovery`).
- Audit logging of job executions and administrative actions.

## 4. Data and communication flows

1. Python transaction generator → `db-primary` (insurance schema) over the Oracle network, using an application-level DB user (not a DBA account).
2. Cron → `scripts/run_backup.sh` → RMAN (command files in `rman/backup/`) → primary backup volume. Exit codes and RMAN log parsed for errors.
3. `scripts/sync_secondary.sh` → checksums (SHA-256) + copies primary backup pieces to the secondary volume, logs sync duration.
4. Measurement scripts query `V$RMAN_BACKUP_JOB_DETAILS`, `V$BACKUP_SET`, `V$BACKUP_PIECE`, `V$ARCHIVED_LOG`, backup manifests, and job logs → JSON/CSV under `evidence/metrics/`.
5. FastAPI backend reads: (a) the same `V$` views via the read-only account, (b) job history / manifests / logs from the filesystem — never raw RMAN output passed through unfiltered to the client.
6. Next.js dashboard calls FastAPI only; it never touches Oracle or Docker directly.
7. DR Lab scenarios operate exclusively against `db-recovery`, restored from the secondary (or primary) backup copy, and are independently verified against the business data recorded in `db-primary` at the chosen point.

## 5. Reliability / maintainability design choices

- RMAN command files are kept separate from orchestration scripts (brief requirement) so each can be tested/read independently.
- Idempotent, lockable backup jobs (file lock) prevent concurrent RMAN runs.
- Configuration (retention days, RPO/RTO targets, dataset size, paths) lives in `config/*.env` / `config/*.yaml`, never hardcoded in scripts.
- The recovery environment is disposable and rebuilt from backups+scripts only — it must never be treated as a second source of truth.

## 6. Diagrams to produce for the report

(Tracked as follow-up; this file is the narrative source they will be drawn from.)
- Overall system architecture diagram (component diagram above, rendered graphically).
- Deployment diagram (Docker Compose services/networks/volumes/ports).
- Sequence diagram for: automated backup run; full database recovery scenario; PITR scenario.
- Conceptual data model for the insurance schema (CLIENTS/POLICIES/CLAIMS/PAYMENTS/TRANSACTION_AUDIT).
