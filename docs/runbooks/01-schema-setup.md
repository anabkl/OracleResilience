# Runbook: Insurance Schema Setup

## Objective

Stand up the insurance business schema (CLIENTS, POLICIES, CLAIMS, PAYMENTS, TRANSACTION_AUDIT) inside the existing `oracle-free` container's `FREEPDB1` pluggable database (see ADR-0003 — this project reuses the user's pre-existing Oracle instance rather than creating its own), with dedicated tablespaces and least-privilege accounts, so the synthetic data generator and later RMAN backup/recovery scenarios have a realistic, recoverable workload to operate against, alongside the pre-existing coursework schemas (`HR`, `LAB_OWNER`, etc.), which are never touched.

## Oracle concepts involved

- **CDB/PDB (multitenant architecture)**: Oracle Database Free is CDB-mandatory. The instance (`ORACLE_SID=FREE`) is the Container Database; our schema lives inside the pre-existing Pluggable Database `FREEPDB1` (not a new PDB — `oracle-free` was already running this PDB for the user's coursework before this project began).
- **Tablespaces**: logical storage containers mapped to physical datafiles. We use two dedicated ones (`TBS_INSURANCE_DATA`, `TBS_INSURANCE_IDX`) instead of the default `USERS` tablespace so that disk usage, I/O, and later a potential partial-restore scenario are all attributable to this project's own schema, not shared system structures.
- **Quotas**: a schema owner can be granted `UNLIMITED TABLESPACE` (system-wide, dangerous) or a specific quota on named tablespaces only. We explicitly revoke the former and grant only the latter — a concrete, demonstrable least-privilege control for the security section of the report.
- **Identity columns** (`GENERATED ALWAYS AS IDENTITY`): Oracle 12c+ syntax for auto-incrementing surrogate keys, replacing the older sequence+trigger pattern.
- **`USING INDEX TABLESPACE ...`**: places a constraint's backing index in a specific tablespace rather than wherever the table happens to live — keeps data and index I/O separated.

## Key commands

```bash
# 0. Confirm oracle-free is running (this project never starts/recreates it)
docker ps --filter "name=oracle-free"

# 1. One-time account/ARCHIVELOG/FRA setup (see docs/decisions/0003-*.md) — each
#    safe to re-run, each invoked by piping the script's own content over stdin
#    since oracle-free has no bind-mounted paths:
set -a; source .env; set +a
docker exec -i -e BACKUP_OPERATOR_USER -e BACKUP_OPERATOR_PASSWORD \
  oracle-free bash < scripts/db/setup/01_create_backup_operator.sh
docker exec -i -e RESILIENCE_MONITOR_USER -e RESILIENCE_MONITOR_PASSWORD \
  oracle-free bash < scripts/db/setup/02_create_monitor_user.sh
docker exec -i -e FRA_SIZE_GB -e FRA_PATH \
  oracle-free bash < scripts/db/setup/03_enable_archivelog_and_fra.sh

# 2. Apply the insurance schema (idempotent — safe to re-run)
scripts/db/apply_schema.sh
```

## How to reproduce manually (without the wrapper script)

`oracle-free` has no bind-mounted volumes, so SQL files are piped over stdin
with `@/dev/stdin`, passing positional substitution variables as extra
arguments — not referenced by an in-container path.

```bash
docker exec -i oracle-free sqlplus -s / as sysdba "@/dev/stdin" FREEPDB1 \
  < database/tablespaces/01_create_tablespaces.sql

docker exec -i oracle-free sqlplus -s / as sysdba "@/dev/stdin" FREEPDB1 insurance_app <password> \
  < database/users/00_create_app_user.sql

docker exec -i oracle-free sqlplus -s / as sysdba "@/dev/stdin" FREEPDB1 insurance_app \
  < database/users/01_grant_schema_quotas.sql

docker exec -i oracle-free sqlplus -s "insurance_app/<password>@//localhost:1521/FREEPDB1" "@/dev/stdin" \
  < database/ddl/01_clients.sql
# ... 02_policies.sql, 03_claims.sql, 04_payments.sql, 05_transaction_audit.sql, same pattern

docker exec -i oracle-free sqlplus -s / as sysdba "@/dev/stdin" FREEPDB1 insurance_app \
  < database/users/02_create_reporting_role.sql
```

## Common errors and what they mean

- `ORA-65096: invalid common user or role name` — a `CREATE USER` statement without `C##` prefix was attempted while connected to `CDB$ROOT`. Only common users (`C##BACKUP_OPERATOR`, `C##RESILIENCE_MONITOR`) need the prefix; the local (PDB-scoped) `insurance_app` user doesn't.
- `ORA-01950: no privileges on tablespace` — the app user's quota grant (`users/01_grant_schema_quotas.sql`) wasn't applied before trying to create tables; run it first.
- `ORA-02436: date or system variable wrongly specified in CHECK constraint` — Oracle rejects non-deterministic functions (`SYSDATE`, `USER`, etc.) inside a `CHECK` constraint. Hit this on `CLIENTS.chk_clients_dob`; fixed by removing the CHECK constraint and enforcing that rule at the application layer instead (the synthetic data generator) — see `database/ddl/01_clients.sql`.
- `ORA-00001: unique constraint violated` on re-running DDL — should not happen; our DDL checks `user_tables`/`user_indexes`/`dba_tablespaces` before creating anything. If it does happen, it means a previous partial run created the object outside of this script's knowledge — inspect with `SELECT object_name, status FROM user_objects;` before taking any corrective action.
- Heredoc into `docker exec` produces no output at all — missing `-i`. `docker exec` only attaches stdin when `-i` is passed; without it, a piped heredoc/script silently never reaches `sqlplus` inside the container.
- Connection via `//localhost:1521/FREEPDB1` fails from the host but works from inside the container — expected; this runs `docker exec` *inside* the container's own network namespace, where 1521 is the container's own listener port, not the host-mapped port.

## Evidence to preserve for the report

- Output of `docker exec ... scripts/db/setup/*.sh` and `scripts/db/apply_schema.sh` (redirect to `evidence/logs/schema_setup_<date>.log`).
- `SELECT tablespace_name, bytes/1024/1024 AS mb FROM dba_data_files;` — proves dedicated tablespaces exist with the expected sizing.
- `SELECT table_name FROM user_tables ORDER BY 1;` run as `insurance_app` — proves all 5 tables exist.
- A read-only query confirming pre-existing coursework objects (`HR`, `LAB_OWNER`, `LAB_READER`, `TESTUSER`, `PDBADMIN`) are unchanged before and after schema deployment.

## Possible professor questions

- *"Why a separate tablespace for indexes?"* — I/O isolation, clearer capacity planning, and it lets us demonstrate datafile-level granularity relevant to Disaster Recovery Scenario B (a *different*, dedicated test tablespace is created specifically for that scenario — this one is for the main schema).
- *"Why identity columns instead of sequences + triggers?"* — Oracle 12c+ native syntax, less code, same underlying mechanism (an Oracle-managed sequence), and avoids the classic sequence/trigger race-condition bugs.
- *"What stops the app user from creating a table in the SYSTEM tablespace?"* — the explicit quota revoke/grant: it has `UNLIMITED` quota only on the two project tablespaces, zero quota elsewhere, enforced by Oracle at `CREATE TABLE`/`CREATE INDEX` time.
- *"Why is TRANSACTION_AUDIT a separate table instead of using Oracle's own flashback/audit features?"* — it is deliberately simple and application-controlled so that RPO/data-loss measurement doesn't depend on optional database features that may not be licensed/enabled in every Oracle edition, while still being verifiable against real `V$` views (SCN) as a cross-check.
