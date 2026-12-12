#!/bin/bash
# Runs on EVERY container start (mounted at /container-entrypoint-startdb.d,
# executed after the database is up — see ADR-0002). Idempotent: only
# performs the mode switch if the database isn't already in ARCHIVELOG mode,
# so it is safe across restarts.
set -euo pipefail

LOG_MODE=$(sqlplus -s / as sysdba <<'EOF'
SET HEADING OFF FEEDBACK OFF PAGESIZE 0 VERIFY OFF
SELECT log_mode FROM v$database;
EXIT;
EOF
)
LOG_MODE_TRIMMED=$(echo "${LOG_MODE}" | tr -d '[:space:]')

if [ "${LOG_MODE_TRIMMED}" = "ARCHIVELOG" ]; then
  echo "[startup] ARCHIVELOG already enabled — nothing to do."
else
  echo "[startup] Enabling ARCHIVELOG mode (current mode: ${LOG_MODE_TRIMMED})..."
  sqlplus -s / as sysdba <<'EOF'
WHENEVER SQLERROR EXIT SQL.SQLCODE
SHUTDOWN IMMEDIATE;
STARTUP MOUNT;
ALTER DATABASE ARCHIVELOG;
ALTER DATABASE OPEN;
EXIT;
EOF
  echo "[startup] ARCHIVELOG mode enabled."
fi

echo "[startup] Sizing Fast Recovery Area to ${FRA_SIZE_GB:-4}G..."
sqlplus -s / as sysdba <<EOF
WHENEVER SQLERROR CONTINUE
ALTER SYSTEM SET DB_RECOVERY_FILE_DEST_SIZE=${FRA_SIZE_GB:-4}G SCOPE=BOTH;
EXIT;
EOF
echo "[startup] FRA sizing applied."
