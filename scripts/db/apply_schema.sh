#!/bin/bash
# OracleResilience — applies the insurance schema (app user, tablespaces,
# quotas, tables, indexes, reporting role) to the existing, reused
# `oracle-free` container (see ADR-0003), in the correct dependency order.
#
# oracle-free has no bind-mounted volumes, so SQL files are piped over
# `docker exec -i ... sqlplus ... @/dev/stdin <args>` rather than referenced
# by an in-container path — this is the pattern proven manually before this
# script was written (see docs/runbooks/01-schema-setup.md).
#
# Safe to re-run: every DDL script is idempotent (checks
# dba_tablespaces/dba_users/user_tables/user_indexes before creating
# anything, never drops existing objects).
#
# Usage: scripts/db/apply_schema.sh
set -Eeuo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"

load_env

CONTAINER="${ORACLE_CONTAINER_NAME:-oracle-free}"
PDB="${ORACLE_PDB_NAME:-FREEPDB1}"
APP_USER="${APP_SCHEMA_USER:?APP_SCHEMA_USER must be set in .env}"
APP_PASSWORD="${APP_SCHEMA_PASSWORD:?APP_SCHEMA_PASSWORD must be set in .env}"

require_container_running "${CONTAINER}"

log_info "Applying schema to PDB '${PDB}' in container '${CONTAINER}'..."

run_as_sysdba() {
  local script_file="$1"; shift
  log_info "  [sysdba] ${script_file}"   # arguments not logged: one of them is a password
  # SET VERIFY OFF stops SQL*Plus from echoing the substituted values (password).
  { echo "SET VERIFY OFF"; cat "${ORACLERESILIENCE_ROOT}/database/${script_file}"; } \
    | docker exec -i "${CONTAINER}" sqlplus -s / as sysdba "@/dev/stdin" "$@"
}

run_as_app_user() {
  local script_file="$1"
  log_info "  [${APP_USER}] ${script_file}"
  # Credentials are sent on stdin (CONNECT inside the session), never on the
  # sqlplus command line, so they cannot be read from `ps` inside the container.
  # ddl_lock_timeout: wait up to 60 s for a busy table instead of failing at
  # once with ORA-00054 (seen once on a laptop while creating IX_PAYMENTS_DATE).
  { printf 'CONNECT %s/"%s"@//localhost:1521/%s\n' "${APP_USER}" "${APP_PASSWORD}" "${PDB}"
    echo "ALTER SESSION SET ddl_lock_timeout = 60;"
    cat "${ORACLERESILIENCE_ROOT}/database/${script_file}"; } \
    | docker exec -i "${CONTAINER}" sqlplus -s /nolog
}

# 0. App schema owner (sysdba, inside the PDB) — created explicitly since
#    oracle-free predates this project and its own first-boot APP_USER
#    auto-creation never ran for us.
run_as_sysdba "users/00_create_app_user.sql" "${PDB}" "${APP_USER}" "${APP_PASSWORD}"

# 1. Tablespaces (sysdba, inside the PDB)
run_as_sysdba "tablespaces/01_create_tablespaces.sql" "${PDB}"

# 2. Quotas / privileges for the app schema owner (sysdba, inside the PDB)
run_as_sysdba "users/01_grant_schema_quotas.sql" "${PDB}" "${APP_USER}"

# 3. Tables + indexes (as the app schema owner itself)
run_as_app_user "ddl/01_clients.sql"
run_as_app_user "ddl/02_policies.sql"
run_as_app_user "ddl/03_claims.sql"
run_as_app_user "ddl/04_payments.sql"
run_as_app_user "ddl/05_transaction_audit.sql"

# 4. Read-only reporting role — must run after tables exist (sysdba, inside the PDB)
run_as_sysdba "users/02_create_reporting_role.sql" "${PDB}" "${APP_USER}"

log_info "Schema applied successfully."
