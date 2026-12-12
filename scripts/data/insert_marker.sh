#!/bin/bash
# OracleResilience — Bash wrapper around insert_marker.py. See that
# script's docstring: this is the precision "last known good transaction"
# instrument the DR Lab scenarios use right before simulating a failure.
#
# Usage: scripts/data/insert_marker.sh [optional free-text note]
# Prints the marker's JSON (transaction_uid, client_id, scn, event_timestamp)
# to stdout on success — callers should capture this, not re-derive it.
set -Eeuo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"

load_env
require_container_running "${ORACLE_CONTAINER_NAME:-oracle-free}"

VENV_PYTHON="${ORACLERESILIENCE_ROOT}/.venv/bin/python3"
[ -x "${VENV_PYTHON}" ] || die "Project venv not found at ${VENV_PYTHON}. Run: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"

"${VENV_PYTHON}" "${SCRIPT_DIR}/insert_marker.py" "$@"
