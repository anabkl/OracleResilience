#!/usr/bin/env bash
# Opens SQL*Plus as the APPLICATION user (insurance_app), like an employee with
# write access would. Used to reproduce the human-error incident for real:
#   DELETE FROM payments WHERE payment_type = 'CLAIM_SETTLEMENT';
#   COMMIT;
# The watchdog detects it within seconds. Type EXIT to leave.
set -euo pipefail
cd "$(dirname "$0")/../.."
set -a; . ./.env; set +a
exec docker exec -it "${ORACLE_CONTAINER_NAME}" sqlplus "${APP_SCHEMA_USER}/${APP_SCHEMA_PASSWORD}@//localhost:1521/${ORACLE_PDB_NAME}"
