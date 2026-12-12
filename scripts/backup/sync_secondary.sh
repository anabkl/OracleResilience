#!/bin/bash
# OracleResilience — thin Bash wrapper around sync_secondary.py: handles
# env loading, container-running check, and locking (Bash's job per the
# project's "Bash orchestrates, never embeds the actual logic" convention
# — the hashing/manifest logic lives in Python where it belongs).
#
# Usage: scripts/backup/sync_secondary.sh
set -Eeuo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"

load_env

CONTAINER="${ORACLE_CONTAINER_NAME:-oracle-free}"
require_container_running "${CONTAINER}"

acquire_lock "sync_secondary"

log_info "Syncing new backup pieces from ${CONTAINER}:${BACKUP_PRIMARY_PATH} to ${BACKUP_SECONDARY_PATH}..."
STATUS=0
python3 "${SCRIPT_DIR}/sync_secondary.py" || STATUS=$?

if [ "${STATUS}" -eq 0 ]; then
  log_info "Secondary sync completed with no checksum failures."
else
  log_error "Secondary sync completed with at least one checksum mismatch — see output above."
fi
exit "${STATUS}"
