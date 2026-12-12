#!/bin/bash
# Runs once, during first-time database initialization only
# (mounted at /container-entrypoint-initdb.d — see ADR-0002).
#
# Creates a COMMON user at CDB$ROOT granted the SYSBACKUP administrative
# privilege. RMAN connects as this account for all backup/recovery
# operations against the CDB service — never as SYSDBA, and never as the
# application schema owner. This closes a gap identified in
# docs/benchmark/comparison-matrix.md: SYSBACKUP is mentioned in reference
# material but never actually used by any of the four benchmarked repos.
set -euo pipefail

: "${BACKUP_OPERATOR_USER:?BACKUP_OPERATOR_USER must be set}"
: "${BACKUP_OPERATOR_PASSWORD:?BACKUP_OPERATOR_PASSWORD must be set}"

echo "[initdb] Creating backup operator account ${BACKUP_OPERATOR_USER}..."

sqlplus -s / as sysdba <<EOF
WHENEVER SQLERROR EXIT SQL.SQLCODE
ALTER SESSION SET CONTAINER = CDB\$ROOT;
CREATE USER ${BACKUP_OPERATOR_USER} IDENTIFIED BY "${BACKUP_OPERATOR_PASSWORD}" CONTAINER=ALL;
GRANT CREATE SESSION TO ${BACKUP_OPERATOR_USER} CONTAINER=ALL;
GRANT SYSBACKUP TO ${BACKUP_OPERATOR_USER};
EXIT;
EOF

echo "[initdb] Backup operator account ready."
