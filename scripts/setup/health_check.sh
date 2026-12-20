#!/usr/bin/env bash
# OracleResilience — post-setup / post-start smoke tests ("make test"
# calls this, and "make status" uses the same checks for its report).
#
# Read-only: never writes, deletes, or triggers a backup. Exits non-zero
# if anything checked is actually broken.
#
# Usage: scripts/setup/health_check.sh
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# shellcheck source=../lib/common.sh
source "${REPO_ROOT}/scripts/lib/common.sh"
load_env 2>/dev/null || true

FAIL=0
pass() { printf "  \033[32m[ok]\033[0m   %s\n" "$1"; }
fail() { printf "  \033[31m[fail]\033[0m %s\n" "$1"; FAIL=$((FAIL + 1)); }

echo "OracleResilience — health check"
echo

CONTAINER="${ORACLE_CONTAINER_NAME:-oracle-free}"
echo "Database"
if docker ps --format '{{.Names}}' 2>/dev/null | grep -qx "${CONTAINER}"; then
  if docker exec -i "${CONTAINER}" sqlplus -s / as sysdba <<'SQL' 2>/dev/null | grep -qE "^[[:space:]]*1[[:space:]]*$"
SET HEADING OFF FEEDBACK OFF PAGESIZE 0 VERIFY OFF
SELECT 1 FROM dual;
EXIT;
SQL
  then
    pass "'${CONTAINER}' is running and accepting connections"
  else
    fail "'${CONTAINER}' is running but not accepting SQL*Plus connections yet (still starting up?)"
  fi
else
  fail "'${CONTAINER}' is not running — start it or run: make start"
fi

echo
echo "Backend API (http://127.0.0.1:${API_PORT:-8001})"
if curl -fsS -o /dev/null "http://127.0.0.1:${API_PORT:-8001}/api/health" 2>/dev/null; then
  pass "backend /api/health responded"
else
  fail "backend did not respond — is it running? (make start / make status)"
fi

echo
echo "Frontend (http://127.0.0.1:3000)"
if curl -fsS -o /dev/null "http://127.0.0.1:3000" 2>/dev/null; then
  pass "frontend responded"
else
  fail "frontend did not respond — is it running? (make start / make status)"
fi

echo
echo "Real database query through the monitor account"
if [ -x "${REPO_ROOT}/backend/.venv/bin/python3" ] && [ -n "${RESILIENCE_MONITOR_USER:-}" ]; then
  RESULT="$(cd "${REPO_ROOT}/backend" && .venv/bin/python3 -c "
from app.db import fetch_one, close_pool
try:
    row = fetch_one('SELECT 1 AS ok FROM dual')
    print('ok' if row and row.get('ok') == 1 else 'bad-row')
except Exception as e:
    print(f'error: {e}')
finally:
    close_pool()
" 2>&1)"
  if [ "${RESULT}" = "ok" ]; then
    pass "a real SELECT through C##RESILIENCE_MONITOR succeeded"
  else
    fail "real DB query failed: ${RESULT}"
  fi
else
  fail "backend venv or monitor credentials not found — run: make setup"
fi

echo
if [ "${FAIL}" -gt 0 ]; then
  echo "${FAIL} check(s) failed."
  exit 1
else
  echo "All checks passed."
  exit 0
fi
