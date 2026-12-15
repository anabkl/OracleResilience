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

Per ADR-0003, this project reuses the user's existing `oracle-free` instance directly rather than running a dedicated primary container.

| Component | Role | Technology |
|---|---|---|
| `oracle-free` (reused, not managed by this project's Compose) | Existing Oracle instance (CDB `FREE`, PDB `FREEPDB1`), now ARCHIVELOG mode, hosts the insurance schema alongside pre-existing coursework schemas (`HR`, `LAB_OWNER`, etc., untouched) | gvenzl/oracle-free 23ai, port 1521, managed via `docker exec`/`docker cp` only |
| `db-recovery` | Isolated recovery sandbox, **not started by default** (`--profile recovery`), used only for DR Lab scenarios A/B/C — the only Oracle container this project actually creates | Same image, pinned by digest, dedicated volume/network, port 1523 |
| RMAN command files | Backup/restore/recovery/validation logic, pure RMAN syntax | `rman/backup/*.rman`, `rman/recovery/*.rman`, `rman/validation/*.rman` |
| Orchestration scripts | Preflight checks, locking, retries, manifests, logging — call RMAN, never embed SQL/RMAN logic themselves | Bash (`scripts/`) + Python (`scheduler/`) |
| Scheduler | Cron-driven automated backup execution | Host or sidecar cron calling `scripts/run_backup.sh` |
| Primary backup storage | RMAN backup sets + autobackups, written inside `oracle-free`'s own writable layer (no bind mounts available — see ADR-0003 §6) | `/opt/oracle/oracleresilience_backups/primary` inside the container |
| Secondary backup copy | Independently accessible copy, exported via `docker cp` to the host filesystem — readable without Docker/Oracle running at all | `OracleResilience/backups/secondary/` (gitignored), mounted read-only into `db-recovery` |
| Measurement framework | Collects actual backup/recovery metrics, exports JSON/CSV | Python (`scripts/lib/measurement.py`) |
| FastAPI backend | Read-only Oracle monitoring + predefined job triggers + evidence APIs | `backend/app/` |
| Next.js frontend | Dashboard: Overview, Backup Mgmt, DR Lab, Storage, Alerts, Reports, Architecture | `frontend/` |
| Evidence store | Logs, metrics, screenshots backing every claim in the report | `evidence/` |

## 3. Security mechanisms (General Guidelines §4.4)

- Least privilege: a dedicated restricted administrative account (SYSBACKUP where supported by Oracle Free's edition features) runs RMAN; a separate read-only monitoring account (`SELECT` on `V$` views only) backs the FastAPI backend. No SYSDBA credential is ever given to the frontend or exposed through any API.
- No Docker socket mount into frontend or backend containers. In the current implementation the FastAPI backend isn't containerized at all — it runs on the host via its own project-local venv (`backend/.venv`), the same way every other script in this project reaches `oracle-free` (`docker exec`/`docker cp` from the host, never from inside a container). This is a direct, deliberate consequence of the rule above: triggering a real backup job (`scripts/backup/run_backup_job.sh`) inherently needs `docker exec` access to `oracle-free`, and the only way to get that without mounting the Docker socket into an app container is to not put the backend in a container. All Oracle data access from the backend itself is pure SQL via the read-only `C##RESILIENCE_MONITOR` account — no `docker exec`/shell call appears anywhere in `backend/app/`, so this isn't a crutch that depends on being host-run; it would still be true if the backend were containerized, except for the one job-trigger endpoint.
- No generic/arbitrary SQL, shell, or RMAN command execution exposed through the API — only a fixed set of predefined, parameterized, authenticated operations (start backup job X, fetch job Y status, etc.).
- Secrets via `.env` (gitignored) + `.env.example` placeholders only; no credentials in Git history, RMAN scripts, or committed logs.
- Destructive recovery operations in the UI require explicit confirmation + verified isolation of the target environment (the UI will refuse to point a destructive recovery action at the live `oracle-free` instance; it only operates against `db-recovery`).
- Audit logging of job executions and administrative actions.

## 4. Data and communication flows

1. Python transaction generator → `oracle-free`/`FREEPDB1` (insurance schema) over the Oracle network, using the `insurance_app` application-level DB user (not a DBA account).
2. Cron → `scripts/run_backup.sh` → RMAN (command files in `rman/backup/`), connected as `C##BACKUP_OPERATOR AS SYSBACKUP` → primary backup storage inside `oracle-free`'s writable layer. Exit codes and RMAN log parsed for errors.
3. `scripts/sync_secondary.sh` → `docker cp` export + SHA-256 checksums → `backups/secondary/` on the host filesystem, logs sync duration.
4. Measurement scripts query `V$RMAN_BACKUP_JOB_DETAILS`, `V$BACKUP_SET`, `V$BACKUP_PIECE`, `V$ARCHIVED_LOG`, backup manifests, and job logs → JSON/CSV under `evidence/metrics/`.
5. FastAPI backend reads: (a) the same `V$` views via the `C##RESILIENCE_MONITOR` read-only account, (b) job history / manifests / logs from the filesystem — never raw RMAN output passed through unfiltered to the client.
6. Next.js dashboard calls FastAPI only; it never touches Oracle or Docker directly.
7. DR Lab scenarios operate exclusively against `db-recovery`, restored from the host-side secondary backup copy (`backups/secondary/`, mounted read-only), and are independently verified against the business data recorded in `oracle-free` at the chosen point.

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
