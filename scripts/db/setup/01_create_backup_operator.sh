#!/bin/bash
# One-time setup script, run manually via docker exec against the existing
# `oracle-free` container (see ADR-0003 — this project reuses that instance
# rather than creating its own, so there is no Compose-managed init hook to
# auto-run this; it is invoked explicitly, exactly once):
#
#   set -a; source .env; set +a
#   docker exec -i -e BACKUP_OPERATOR_USER -e BACKUP_OPERATOR_PASSWORD \
#     oracle-free bash < scripts/db/setup/01_create_backup_operator.sh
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

echo "[initdb] Ensuring backup operator account ${BACKUP_OPERATOR_USER} exists..."

# Idempotent: CREATE USER only runs if the account doesn't already exist
# (safely re-runnable — "all initialization procedures must be safely
# repeatable"); grants are reapplied every time regardless, which is
# itself idempotent (re-granting an already-held privilege is a no-op).
sqlplus -s / as sysdba <<EOF
WHENEVER SQLERROR EXIT SQL.SQLCODE
ALTER SESSION SET CONTAINER = CDB\$ROOT;
DECLARE
  v_count NUMBER;
BEGIN
  SELECT COUNT(*) INTO v_count FROM dba_users WHERE username = UPPER('${BACKUP_OPERATOR_USER}');
  IF v_count = 0 THEN
    EXECUTE IMMEDIATE 'CREATE USER ${BACKUP_OPERATOR_USER} IDENTIFIED BY "${BACKUP_OPERATOR_PASSWORD}" CONTAINER=ALL';
  END IF;
END;
/
GRANT CREATE SESSION TO ${BACKUP_OPERATOR_USER} CONTAINER=ALL;
GRANT SYSBACKUP TO ${BACKUP_OPERATOR_USER};
EXIT;
EOF

echo "[initdb] Backup operator account ready."
