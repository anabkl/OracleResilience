#!/bin/bash
# OracleResilience — preflight checks run before any RMAN backup job.
# Fails fast (non-zero exit) on anything that would make starting the job
# pointless or risky: container down, host disk too full, or FRA already
# critically full (RMAN backups and archivelog generation would eventually
# stall on a full FRA, so this is checked ahead of time rather than
# discovered mid-backup).
#
# Usage: scripts/preflight/check_before_backup.sh
# Exit 0 = safe to proceed. Non-zero = do not start the backup job.
set -Eeuo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"

load_env

CONTAINER="${ORACLE_CONTAINER_NAME:-oracle-free}"
MIN_HOST_FREE_GB="${PREFLIGHT_MIN_HOST_FREE_GB:-2}"
MAX_FRA_USED_PCT="${PREFLIGHT_MAX_FRA_USED_PCT:-90}"
MONITOR_USER="${RESILIENCE_MONITOR_USER:?RESILIENCE_MONITOR_USER must be set in .env}"
MONITOR_PASSWORD="${RESILIENCE_MONITOR_PASSWORD:?RESILIENCE_MONITOR_PASSWORD must be set in .env}"

log_info "Preflight: checking container '${CONTAINER}' is running..."
require_container_running "${CONTAINER}"

log_info "Preflight: checking host free disk space (minimum ${MIN_HOST_FREE_GB} GB)..."
HOST_FREE_KB=$(df -Pk / | awk 'NR==2 {print $4}')
HOST_FREE_GB=$((HOST_FREE_KB / 1024 / 1024))
if [ "${HOST_FREE_GB}" -lt "${MIN_HOST_FREE_GB}" ]; then
  die "Host free disk space (${HOST_FREE_GB} GB) is below the ${MIN_HOST_FREE_GB} GB preflight minimum. Refusing to start a backup job."
fi
log_info "Preflight: host free disk OK (${HOST_FREE_GB} GB)."

log_info "Preflight: checking Fast Recovery Area usage..."
FRA_USED_PCT=$(docker_exec_sqlplus "${CONTAINER}" "${MONITOR_USER}/${MONITOR_PASSWORD}" <<'EOF' | tr -d '[:space:]'
SET HEADING OFF FEEDBACK OFF PAGESIZE 0 VERIFY OFF
SELECT ROUND(SUM(space_used)/SUM(space_limit)*100)
FROM v$recovery_file_dest
WHERE space_limit > 0;
EXIT;
EOF
)
if [ -n "${FRA_USED_PCT}" ] && [ "${FRA_USED_PCT}" -ge "${MAX_FRA_USED_PCT}" ] 2>/dev/null; then
  die "Fast Recovery Area is ${FRA_USED_PCT}% full (threshold ${MAX_FRA_USED_PCT}%). Run crosscheck_and_cleanup.rman or extend FRA_SIZE_GB before backing up."
fi
log_info "Preflight: FRA usage OK (${FRA_USED_PCT:-unknown}%)."

log_info "Preflight: all checks passed."
