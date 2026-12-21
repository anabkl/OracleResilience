#!/bin/bash
# One-time (but safely re-runnable) setup script: configures the Fast
# Recovery Area and enables ARCHIVELOG mode on the existing `oracle-free`
# container (see ADR-0003). Run manually via docker exec:
#
#   set -a; source .env; set +a
#   docker exec -i -e FRA_SIZE_GB oracle-free bash < scripts/db/setup/03_enable_archivelog_and_fra.sh
#
# Idempotent: skips the ARCHIVELOG mode switch (and the restart it
# requires) if already enabled; FRA sizing/destination and PDB save-state
# are safe to reapply every time. This causes a brief SHUTDOWN
# IMMEDIATE/STARTUP MOUNT/OPEN cycle THE FIRST TIME ONLY — verify no
# important session is active first (see docs/runbooks/02-archivelog-fra-setup.md).
set -euo pipefail

FRA_PATH="${FRA_PATH:-/opt/oracle/fast_recovery_area}"
FRA_SIZE_GB="${FRA_SIZE_GB:-4}"

echo "[setup] Ensuring FRA directory ${FRA_PATH} exists..."
mkdir -p "${FRA_PATH}"

echo "[setup] Setting FRA size to ${FRA_SIZE_GB}G and destination to ${FRA_PATH}..."
sqlplus -s / as sysdba <<EOF
WHENEVER SQLERROR EXIT SQL.SQLCODE
ALTER SYSTEM SET db_recovery_file_dest_size=${FRA_SIZE_GB}G SCOPE=BOTH;
-- RPO 5 min: force a log switch at least every 240 s, so no redo stays
-- unarchived (and unprotected) longer than the RPO even when the load is low.
ALTER SYSTEM SET archive_lag_target=240 SCOPE=BOTH;
ALTER SYSTEM SET db_recovery_file_dest='${FRA_PATH}' SCOPE=BOTH;
EXIT;
EOF

LOG_MODE=$(sqlplus -s / as sysdba <<'EOF'
SET HEADING OFF FEEDBACK OFF PAGESIZE 0 VERIFY OFF
SELECT log_mode FROM v$database;
EXIT;
EOF
)
LOG_MODE_TRIMMED=$(echo "${LOG_MODE}" | tr -d '[:space:]')

if [ "${LOG_MODE_TRIMMED}" = "ARCHIVELOG" ]; then
  echo "[setup] ARCHIVELOG already enabled — skipping the restart."
else
  echo "[setup] Enabling ARCHIVELOG mode (current mode: ${LOG_MODE_TRIMMED})..."
  echo "[setup] This requires a brief SHUTDOWN IMMEDIATE / STARTUP MOUNT / OPEN cycle."
  sqlplus -s / as sysdba <<'EOF'
WHENEVER SQLERROR EXIT SQL.SQLCODE
SHUTDOWN IMMEDIATE;
STARTUP MOUNT;
ALTER DATABASE ARCHIVELOG;
ALTER DATABASE OPEN;
EXIT;
EOF
  echo "[setup] ARCHIVELOG mode enabled."
fi

echo "[setup] Persisting PDB open state across future CDB restarts..."
sqlplus -s / as sysdba <<'EOF'
ALTER PLUGGABLE DATABASE ALL SAVE STATE;
EXIT;
EOF

echo "[setup] ARCHIVELOG + FRA setup complete."
