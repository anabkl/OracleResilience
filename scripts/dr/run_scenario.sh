#!/bin/bash
# OracleResilience — entry point for the automated DR Lab (see dr_lab.py).
#
# Usage: scripts/dr/run_scenario.sh B|C|A|all [--gap SECONDS]
#   B   datafile loss, online repair on the primary
#   C   human error, PDB point-in-time recovery on the primary
#   A   site disaster, full rebuild on db-recovery from the separate copy
#       (leaves the primary stopped; restart it with: docker compose up -d db-primary)
set -Eeuo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"
load_env
require_container_running "${ORACLE_CONTAINER_NAME}"
cd "${ORACLERESILIENCE_ROOT}"
exec "${ORACLERESILIENCE_ROOT}/.venv/bin/python3" "${SCRIPT_DIR}/dr_lab.py" "$@"
