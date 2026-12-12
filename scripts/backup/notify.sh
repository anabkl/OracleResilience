#!/bin/bash
# OracleResilience — best-effort job notification. Posts a small JSON
# payload to NOTIFY_WEBHOOK_URL (.env) if one is configured; if not,
# logs and returns success — a missing webhook is a valid, documented
# lab-scale configuration, not an error condition that should fail a job.
#
# Usage: scripts/backup/notify.sh <status: SUCCESS|PARTIAL|FAILED> <job_type> <message>
set -Eeuo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"

load_env

[ "$#" -ge 3 ] || die "Usage: $0 <status> <job_type> <message>"
STATUS="$1"; JOB_TYPE="$2"; MESSAGE="$3"

if [ -z "${NOTIFY_WEBHOOK_URL:-}" ]; then
  log_info "No NOTIFY_WEBHOOK_URL configured — skipping notification (status=${STATUS}, job=${JOB_TYPE})."
  exit 0
fi

PAYLOAD=$(python3 -c '
import json, sys
print(json.dumps({"project": "OracleResilience", "status": sys.argv[1], "job_type": sys.argv[2], "message": sys.argv[3]}))
' "${STATUS}" "${JOB_TYPE}" "${MESSAGE}")

if curl --fail --silent --show-error --max-time 10 \
  -H 'Content-Type: application/json' \
  -d "${PAYLOAD}" \
  "${NOTIFY_WEBHOOK_URL}" >/dev/null; then
  log_info "Notification sent (status=${STATUS}, job=${JOB_TYPE})."
else
  log_warn "Notification webhook call failed (status=${STATUS}, job=${JOB_TYPE}) — continuing anyway, this never fails the job itself."
fi
exit 0
