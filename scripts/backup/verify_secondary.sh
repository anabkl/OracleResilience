#!/bin/bash
# OracleResilience — runs the integrity audit of the separate backup copy and
# raises an alert if any piece is missing or altered. Scheduled daily by cron.
# Usage: scripts/backup/verify_secondary.sh
set -Eeuo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"
load_env
cd "${ORACLERESILIENCE_ROOT}"
if python3 "${SCRIPT_DIR}/verify_secondary.py"; then
  "${SCRIPT_DIR}/notify.sh" "SUCCESS" "secondary_audit" "Separate backup copy audit: all pieces intact."
else
  "${SCRIPT_DIR}/notify.sh" "FAILED" "secondary_audit" "Separate backup copy audit: missing or corrupted piece(s) detected. Do NOT rely on this copy until re-synced."
  exit 1
fi
