#!/bin/bash
# Thin wrapper: load .env, require the container running (needed to run
# RMAN's REPORT OBSOLETE), take the shared pipeline lock (this must never
# race a concurrent backup/sync/verify job — see acquire_pipeline_lock's
# own comment for why), then run the dry-run-by-default secondary
# retention check. See retention_secondary.py's own docstring for the
# full safety model: deletion requires both --delete and
# --confirm-candidates <path>, every time.
#
# Usage: scripts/backup/retention_secondary.sh [--delete --confirm-candidates <path>]
set -Eeuo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"

load_env
CONTAINER="${ORACLE_CONTAINER_NAME:-oracle-free}"
require_container_running "${CONTAINER}"
acquire_pipeline_lock

python3 "${SCRIPT_DIR}/retention_secondary.py" "$@"
