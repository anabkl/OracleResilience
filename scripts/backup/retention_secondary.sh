#!/bin/bash
# Thin wrapper: load .env, require the container running (needed to list
# primary's current pieces), then run the dry-run-by-default secondary
# retention check. See retention_secondary.py's own docstring for the
# full safety model — this never deletes anything unless you pass
# --delete yourself, every time.
#
# Usage: scripts/backup/retention_secondary.sh [--delete]
set -Eeuo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"

load_env
CONTAINER="${ORACLE_CONTAINER_NAME:-oracle-free}"
require_container_running "${CONTAINER}"

python3 "${SCRIPT_DIR}/retention_secondary.py" "$@"
