#!/bin/bash
# Thin wrapper: load .env, then run the independent secondary-copy
# re-verification (see verify_secondary.py's own docstring for why this
# is separate from sync_secondary.sh's at-copy-time check).
#
# Deliberately not wired into every run_backup_job.sh run: re-hashing
# every piece on every backup would mean repeatedly reading the entire
# secondary copy's contents (which only grows), wasted CPU/IO for a lab
# machine with limited resources. Run this periodically instead (e.g. a
# weekly cron line, or by hand before a report/demo).
#
# Usage: scripts/backup/verify_secondary.sh
set -Eeuo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"

load_env
acquire_pipeline_lock
python3 "${SCRIPT_DIR}/verify_secondary.py"
