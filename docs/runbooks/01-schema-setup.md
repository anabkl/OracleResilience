# Runbook: Insurance Schema Setup

## Objective

Stand up the insurance business schema (CLIENTS, POLICIES, CLAIMS, PAYMENTS, TRANSACTION_AUDIT) inside the project's dedicated PDB, with dedicated tablespaces and least-privilege accounts, so the synthetic data generator and later RMAN backup/recovery scenarios have a realistic, recoverable workload to operate against.

## Oracle concepts involved

- **CDB/PDB (multitenant architecture)**: Oracle Database Free is CDB-mandatory. The instance (`ORACLE_SID=FREE`) is the Container Database; our schema lives inside a Pluggable Database named `RESILPDB`, created automatically at first boot via the `ORACLE_DATABASE` environment variable on the `gvenzl/oracle-free` image.
- **Tablespaces**: logical storage containers mapped to physical datafiles. We use two dedicated ones (`TBS_INSURANCE_DATA`, `TBS_INSURANCE_IDX`) instead of the default `USERS` tablespace so that disk usage, I/O, and later a potential partial-restore scenario are all attributable to this project's own schema, not shared system structures.
- **Quotas**: a schema owner can be granted `UNLIMITED TABLESPACE` (system-wide, dangerous) or a specific quota on named tablespaces only. We explicitly revoke the former and grant only the latter — a concrete, demonstrable least-privilege control for the security section of the report.
- **Identity columns** (`GENERATED ALWAYS AS IDENTITY`): Oracle 12c+ syntax for auto-incrementing surrogate keys, replacing the older sequence+trigger pattern.
- **`USING INDEX TABLESPACE ...`**: places a constraint's backing index in a specific tablespace rather than wherever the table happens to live — keeps data and index I/O separated.

## Key commands

```bash
# 1. Bring up the primary database (after confirming oracle-free is stopped)
docker compose up -d db-primary

# 2. Watch it become healthy (first boot can take 1-3 minutes)
docker compose ps
docker logs -f oracleresilience-db-primary

# 3. Apply the schema (idempotent — safe to re-run)
scripts/db/apply_schema.sh
```

## How to reproduce manually (without the wrapper script)

```bash
docker exec -it oracleresilience-db-primary sqlplus / as sysdba
SQL> ALTER SESSION SET CONTAINER = RESILPDB;
SQL> @/database/tablespaces/01_create_tablespaces.sql RESILPDB
SQL> @/database/users/01_grant_schema_quotas.sql RESILPDB insurance_app
SQL> exit

docker exec -it oracleresilience-db-primary sqlplus insurance_app/<password>@//localhost:1521/RESILPDB
SQL> @/database/ddl/01_clients.sql
SQL> @/database/ddl/02_policies.sql
SQL> @/database/ddl/03_claims.sql
SQL> @/database/ddl/04_payments.sql
SQL> @/database/ddl/05_transaction_audit.sql
```

## Common errors and what they mean

- `ORA-65096: invalid common user or role name` — a `CREATE USER` statement without `C##` prefix was attempted while connected to `CDB$ROOT`. Only common users need the prefix; local (PDB-scoped) users like `insurance_app` don't.
- `ORA-01950: no privileges on tablespace` — the app user's quota grant (`users/01_grant_schema_quotas.sql`) wasn't applied before trying to create tables; run it first.
- `ORA-00001: unique constraint violated` on re-running DDL — should not happen; our DDL checks `user_tables`/`user_indexes`/`dba_tablespaces` before creating anything. If it does happen, it means a previous partial run created the object outside of this script's knowledge — inspect with `SELECT object_name, status FROM user_objects;` before taking any corrective action.
- Connection via `//localhost:1521/RESILPDB` fails from the host (not from inside the container) — expected; the app-user connection script runs `docker exec` *inside* the container's network namespace where port 1521 is the container's own listener port, not the host-mapped 1522.

## Evidence to preserve for the report

- `docker logs oracleresilience-db-primary` output showing successful PDB creation and the `01_enable_archivelog.sh` startup script's idempotent check.
- Output of `scripts/db/apply_schema.sh` (redirect to `evidence/logs/schema_setup_<date>.log`).
- `SELECT tablespace_name, bytes/1024/1024 AS mb FROM dba_data_files;` — proves dedicated tablespaces exist with the expected sizing.
- `SELECT table_name FROM user_tables ORDER BY 1;` run as `insurance_app` — proves all 5 tables exist.

## Possible professor questions

- *"Why a separate tablespace for indexes?"* — I/O isolation, clearer capacity planning, and it lets us demonstrate datafile-level granularity relevant to Disaster Recovery Scenario B (a *different*, dedicated test tablespace is created specifically for that scenario — this one is for the main schema).
- *"Why identity columns instead of sequences + triggers?"* — Oracle 12c+ native syntax, less code, same underlying mechanism (an Oracle-managed sequence), and avoids the classic sequence/trigger race-condition bugs.
- *"What stops the app user from creating a table in the SYSTEM tablespace?"* — the explicit quota revoke/grant: it has `UNLIMITED` quota only on the two project tablespaces, zero quota elsewhere, enforced by Oracle at `CREATE TABLE`/`CREATE INDEX` time.
- *"Why is TRANSACTION_AUDIT a separate table instead of using Oracle's own flashback/audit features?"* — it is deliberately simple and application-controlled so that RPO/data-loss measurement doesn't depend on optional database features that may not be licensed/enabled in every Oracle edition, while still being verifiable against real `V$` views (SCN) as a cross-check.
