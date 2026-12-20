#!/usr/bin/env bash
# OracleResilience — "make credentials": shows which .env credentials are
# configured, WITHOUT ever printing a real value. Pure presence/length
# check, never a cat/grep of the actual secret.
#
# Usage: scripts/setup/show_credentials.sh
set -Eeuo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ENV_FILE="${REPO_ROOT}/.env"

echo "OracleResilience — credential status (values never shown)"
echo

if [ ! -f "${ENV_FILE}" ]; then
  echo "No .env found. Run: scripts/setup/init_env.sh"
  exit 1
fi

check() {
  local key="$1" label="$2"
  local value
  value="$(grep -E "^${key}=" "${ENV_FILE}" | head -1 | cut -d= -f2- || true)"
  if [ -z "${value}" ]; then
    printf "  \033[31m[missing]\033[0m %-28s %s\n" "${key}" "${label}"
  elif [[ "${value}" == changeme_* ]]; then
    printf "  \033[33m[placeholder]\033[0m %-28s %s — still the template default, rotate it\n" "${key}" "${label}"
  else
    printf "  \033[32m[set]\033[0m %-28s %s (%d chars)\n" "${key}" "${label}" "${#value}"
  fi
}

check "BACKUP_OPERATOR_PASSWORD" "RMAN SYSBACKUP account"
check "RESILIENCE_MONITOR_PASSWORD" "Dashboard read-only account"
check "APP_SCHEMA_PASSWORD" "Insurance schema owner"
check "ORACLE_RECOVERY_PASSWORD" "db-recovery sandbox"
check "API_AUTH_PASSWORD" "Dashboard login"
check "API_SECRET_KEY" "Backend session/signing key"

echo
echo "To regenerate every locally-managed credential above: scripts/setup/init_env.sh --force"
echo "  (this rotates them in .env only — you'd also need to re-run the relevant"
echo "  scripts/db/setup/*.sh step so the database side matches the new value)."
echo
echo "The oracle-free container's own SYS/SYSTEM password is deliberately NOT"
echo "listed here — this project never reads or stores it (CLAUDE.md rule 7)."
echo "If it was ever exposed, see docs/runbooks/13-sys-credential-rotation.md"
echo "for safe, interactive rotation instructions that never go through Claude."
