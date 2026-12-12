#!/bin/bash
# OracleResilience — Bash wrapper around generate_synthetic_data.py: loads
# .env, confirms the container is up, and runs the generator through the
# project venv (see requirements.txt — python-oracledb thin mode, no
# Oracle Client needed on the host).
#
# Usage: scripts/data/generate_synthetic_data.sh
set -Eeuo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"

load_env
require_container_running "${ORACLE_CONTAINER_NAME:-oracle-free}"

VENV_PYTHON="${ORACLERESILIENCE_ROOT}/.venv/bin/python3"
[ -x "${VENV_PYTHON}" ] || die "Project venv not found at ${VENV_PYTHON}. Run: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"

log_info "Generating synthetic insurance dataset (targets: ${DATASET_SIZE_CLIENTS:-?} clients, ${DATASET_SIZE_POLICIES:-?} policies, ${DATASET_SIZE_CLAIMS:-?} claims)..."
"${VENV_PYTHON}" "${SCRIPT_DIR}/generate_synthetic_data.py"
log_info "Synthetic data generation finished."
