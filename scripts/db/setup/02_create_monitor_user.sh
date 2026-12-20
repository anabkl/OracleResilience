#!/bin/bash
# One-time setup script, run manually via docker exec against the existing
# `oracle-free` container (see ADR-0003):
#
#   set -a; source .env; set +a
#   docker exec -i -e RESILIENCE_MONITOR_USER -e RESILIENCE_MONITOR_PASSWORD \
#     oracle-free bash < scripts/db/setup/02_create_monitor_user.sh
#
# Creates a COMMON, read-only monitoring user granted only CREATE SESSION +
# SELECT_CATALOG_ROLE (no table/DML privileges anywhere). This is the ONLY
# account the FastAPI backend is ever allowed to use. It must never be able
# to run a backup, recovery, or any data-changing operation.
#
# Both grants use CONTAINER=ALL deliberately: for a common (C##) user, a
# role/privilege granted from CDB$ROOT without CONTAINER=ALL only applies
# in the root container, not inside FREEPDB1 — discovered when the FastAPI
# backend's first real V$DATABASE query from a FREEPDB1 connection failed
# with ORA-00942 despite DBA_ROLE_PRIVS showing the role granted; SESSION_ROLES
# was empty in the PDB session, confirming the role simply wasn't enabled
# there. Re-granting both with CONTAINER=ALL fixed it immediately.
set -euo pipefail

: "${RESILIENCE_MONITOR_USER:?RESILIENCE_MONITOR_USER must be set}"
: "${RESILIENCE_MONITOR_PASSWORD:?RESILIENCE_MONITOR_PASSWORD must be set}"

echo "[initdb] Ensuring read-only monitoring account ${RESILIENCE_MONITOR_USER} exists..."

# Idempotent — see 01_create_backup_operator.sh's comment for why.
sqlplus -s / as sysdba <<EOF
WHENEVER SQLERROR EXIT SQL.SQLCODE
ALTER SESSION SET CONTAINER = CDB\$ROOT;
DECLARE
  v_count NUMBER;
BEGIN
  SELECT COUNT(*) INTO v_count FROM dba_users WHERE username = UPPER('${RESILIENCE_MONITOR_USER}');
  IF v_count = 0 THEN
    EXECUTE IMMEDIATE 'CREATE USER ${RESILIENCE_MONITOR_USER} IDENTIFIED BY "${RESILIENCE_MONITOR_PASSWORD}" CONTAINER=ALL';
  END IF;
END;
/
GRANT CREATE SESSION TO ${RESILIENCE_MONITOR_USER} CONTAINER=ALL;
GRANT SELECT_CATALOG_ROLE TO ${RESILIENCE_MONITOR_USER} CONTAINER=ALL;
EXIT;
EOF

echo "[initdb] Monitoring account ready (CREATE SESSION + SELECT_CATALOG_ROLE only)."
