# ADR-0002: Oracle image pin and CDB/PDB topology

- **Status**: Accepted
- **Date**: 2026-12-12

## Context

The host already has `gvenzl/oracle-free:latest` pulled (digest `sha256:7ed34d0ade89c91a553c9cbe9d42457c758fa29a762aaaa3137541ff30a2d1cb`, Oracle Database Free **26ai**, `ORACLE_HOME=/opt/oracle/product/26ai/dbhomeFree`). Reusing it avoids a second multi-GB pull against the ~20 GB free-disk budget. Oracle Database Free is CDB-mandatory: every instance is a Container Database with at least one Pluggable Database. The benchmark (`docs/benchmark/comparison-matrix.md`) found that 3 of 4 reference repos get CDB/PDB handling wrong or skip it entirely — this project must get it right from the start.

Confirmed image facts (official `gvenzl/oci-oracle-free` docs):
- `ORACLE_PASSWORD` (required): sets SYS/SYSTEM password.
- `ORACLE_DATABASE`: creates/names a PDB (default otherwise `FREEPDB1`).
- `APP_USER` / `APP_USER_PASSWORD`: creates a basic schema user inside that PDB automatically.
- Init hooks: `/container-entrypoint-initdb.d` (first-time DB creation only) and `/container-entrypoint-startdb.d` (every container start, after DB is open).
- Default port 1521 inside the container; `healthcheck.sh` is the documented readiness probe.
- All `*_PASSWORD` variables support a `_FILE` suffix for secret-file-based injection.

## Decision

1. **Pin the image by digest**, not `:latest`, in `docker-compose.yml`, so a future `docker pull` elsewhere can't silently change the Oracle version mid-project:
   `gvenzl/oracle-free@sha256:7ed34d0ade89c91a553c9cbe9d42457c758fa29a762aaaa3137541ff30a2d1cb`
2. **PDB name**: `ORACLE_DATABASE=RESILPDB` — a project-named PDB rather than relying on the generic default `FREEPDB1`, so logs/queries/report screenshots are unambiguous about which project they belong to.
3. **Account topology** (full rationale in `.claude/skills/backup-automation-security/SKILL.md`):
   - `APP_USER`/`APP_USER_PASSWORD` creates the base insurance-schema owner automatically inside `RESILPDB` at first boot; the full DDL (tablespaces, constraints, indexes) is then applied by `database/ddl/` scripts, not by the image's own basic user creation.
   - A **common user** `C##BACKUP_OPERATOR` is created at `CDB$ROOT` via an init script and granted the `SYSBACKUP` administrative privilege. RMAN connects to the **CDB service** (not the PDB service) as this user for whole-database and archivelog backups, since RMAN's database-level backup operates at the CDB level. This directly closes the gap identified in the benchmark: `SYSBACKUP` is named in the reference repos' documentation but never actually used in any of their scripts.
   - A second common user `C##RESILIENCE_MONITOR` is granted `CREATE SESSION` + `SELECT_CATALOG_ROLE` only (no table access), used exclusively by the FastAPI backend's read-only monitoring queries, mirroring `oracle-dba-operations-lab`'s correct least-privilege pattern but applied to both CDB and PDB-level views.
4. **ARCHIVELOG mode** is enabled via an idempotent `/container-entrypoint-startdb.d` shell script that checks `V$DATABASE.LOG_MODE` and only performs the `SHUTDOWN IMMEDIATE` → `STARTUP MOUNT` → `ALTER DATABASE ARCHIVELOG` → `ALTER DATABASE OPEN` sequence if not already in `ARCHIVELOG` mode — safe to run on every container start, including restarts after the first.

## Consequences

- Every RMAN/backup/recovery script and every monitoring query must be explicit about whether it targets `CDB$ROOT`, the `RESILPDB` PDB, or a specific datafile — enforced as a standing rule in `.claude/skills/oracle-rman-engineering/SKILL.md` and `.claude/skills/disaster-recovery-measurement/SKILL.md`.
- Backup/recovery operations must use the CDB service name (`FREE`, the instance's `ORACLE_SID`) for RMAN target connections, while application traffic and the insurance schema connect via the `RESILPDB` PDB service.
- If Oracle 26ai's `SYSBACKUP` implementation or view visibility differs from documented 19c behavior, this will be verified empirically against the running container and any deviation recorded as a new ADR or an update to this one — not silently worked around.
