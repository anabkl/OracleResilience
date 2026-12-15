#!/bin/bash
# OracleResilience — Bash wrapper around measure_rpo.py. See that
# script's docstring for the full measurement methodology.
#
# Usage: scripts/data/measure_rpo.sh
set -Eeuo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"

load_env
require_container_running "${ORACLE_CONTAINER_NAME:-oracle-free}"

python3 "${SCRIPT_DIR}/measure_rpo.py"
