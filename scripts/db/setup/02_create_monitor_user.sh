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
set -euo pipefail

: "${RESILIENCE_MONITOR_USER:?RESILIENCE_MONITOR_USER must be set}"
: "${RESILIENCE_MONITOR_PASSWORD:?RESILIENCE_MONITOR_PASSWORD must be set}"

echo "[initdb] Creating read-only monitoring account ${RESILIENCE_MONITOR_USER}..."

sqlplus -s / as sysdba <<EOF
WHENEVER SQLERROR EXIT SQL.SQLCODE
ALTER SESSION SET CONTAINER = CDB\$ROOT;
CREATE USER ${RESILIENCE_MONITOR_USER} IDENTIFIED BY "${RESILIENCE_MONITOR_PASSWORD}" CONTAINER=ALL;
GRANT CREATE SESSION TO ${RESILIENCE_MONITOR_USER} CONTAINER=ALL;
GRANT SELECT_CATALOG_ROLE TO ${RESILIENCE_MONITOR_USER};
EXIT;
EOF

echo "[initdb] Monitoring account ready (CREATE SESSION + SELECT_CATALOG_ROLE only)."
