#!/bin/bash
# OracleResilience — the backup automation engine's main entry point. This
# is what Cron actually calls (see scheduler/). Composes everything built
# so far into one job: preflight checks -> RMAN backup (with retry) ->
# crosscheck/cleanup -> secondary-copy sync+checksum -> job history record
# -> notification. Every piece is itself independently runnable and
# testable (scripts/preflight/, scripts/backup/run_rman.sh,
# scripts/backup/sync_secondary.sh) — this script only sequences them and
# tracks timing/outcome.
#
# Usage: scripts/backup/run_backup_job.sh <level0|level1_cumulative|level1_differential|archivelog>
#
# Exit codes: 0 = full success (backup + secondary sync both OK).
#             1 = backup itself failed after retries.
#             2 = backup succeeded but the secondary-copy sync failed —
#                 recoverable from primary storage alone, but the mandated
#                 "separate backup copy" is not currently in sync; treat
#                 as degraded, not catastrophic.
set -Eeuo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"

load_env

[ "$#" -ge 1 ] || die "Usage: $0 <level0|level1_cumulative|level1_differential|archivelog>"
JOB_TYPE="$1"

case "${JOB_TYPE}" in
  level0)              RMAN_FILE="rman/backup/level0_full.rman" ;;
  level1_cumulative)    RMAN_FILE="rman/backup/level1_cumulative.rman" ;;
  level1_differential)  RMAN_FILE="rman/backup/level1_differential.rman" ;;
  archivelog)           RMAN_FILE="rman/backup/archivelog_only.rman" ;;
  *) die "Unknown job type '${JOB_TYPE}'. Expected: level0|level1_cumulative|level1_differential|archivelog" ;;
esac

CONTAINER="${ORACLE_CONTAINER_NAME:-oracle-free}"
# Fault-injection hook used only by tests/run_all_tests.sh (never set in .env):
# points RMAN at a destination that does not exist, to prove that failures
# are retried, recorded and alerted.
BACKUP_PRIMARY_PATH="${OR_FAULT_BACKUP_PATH:-${BACKUP_PRIMARY_PATH}}"
MAX_RETRIES="${BACKUP_MAX_RETRIES:-2}"
RETRY_DELAY_SECONDS="${BACKUP_RETRY_DELAY_SECONDS:-30}"

acquire_pipeline_lock
acquire_lock "backup_job"

JOB_ID="${JOB_TYPE}_$(date -u +%Y%m%dT%H%M%SZ)"
START_MS=$(now_epoch_ms)
log_info "=== Backup job '${JOB_ID}' starting ==="

if ! "${SCRIPT_DIR}/../preflight/check_before_backup.sh"; then
  log_error "Preflight checks failed — aborting before touching RMAN."
  END_MS=$(now_epoch_ms)
  python3 "${SCRIPT_DIR}/record_job_history.py" \
    --job-id "${JOB_ID}" --job-type "${JOB_TYPE}" \
    --backup-status "SKIPPED" --sync-status "SKIPPED" --overall-status "FAILED" \
    --start-ms "${START_MS}" --end-ms "${END_MS}" --duration-ms "$((END_MS - START_MS))" \
    --attempts 0
  "${SCRIPT_DIR}/notify.sh" "FAILED" "${JOB_TYPE}" "Job ${JOB_ID}: preflight checks failed, backup not attempted."
  exit 1
fi

SIZE_BEFORE=$(docker exec "${CONTAINER}" bash -c "du -sb '${BACKUP_PRIMARY_PATH}' 2>/dev/null | cut -f1" || echo 0)

attempt=0
BACKUP_STATUS="FAILED"
while [ "${attempt}" -le "${MAX_RETRIES}" ]; do
  attempt=$((attempt + 1))
  log_info "Backup attempt ${attempt}/$((MAX_RETRIES + 1)) (${RMAN_FILE})..."
  if "${SCRIPT_DIR}/run_rman.sh" "${RMAN_FILE}" "${BACKUP_PRIMARY_PATH}"; then
    BACKUP_STATUS="SUCCESS"
    break
  fi
  log_warn "Backup attempt ${attempt} failed."
  if [ "${attempt}" -le "${MAX_RETRIES}" ]; then
    log_info "Retrying in ${RETRY_DELAY_SECONDS}s..."
    sleep "${RETRY_DELAY_SECONDS}"
  fi
done

SIZE_AFTER=$(docker exec "${CONTAINER}" bash -c "du -sb '${BACKUP_PRIMARY_PATH}' 2>/dev/null | cut -f1" || echo 0)
SIZE_DELTA=$((SIZE_AFTER - SIZE_BEFORE))

SYNC_STATUS="SKIPPED"
if [ "${BACKUP_STATUS}" = "SUCCESS" ]; then
  "${SCRIPT_DIR}/run_rman.sh" rman/validation/crosscheck_and_cleanup.rman \
    || log_warn "crosscheck/cleanup reported an issue (non-fatal to this job)."

  if "${SCRIPT_DIR}/sync_secondary.sh"; then
    SYNC_STATUS="SUCCESS"
  else
    SYNC_STATUS="FAILED"
  fi
fi

END_MS=$(now_epoch_ms)
DURATION_MS=$((END_MS - START_MS))

if [ "${BACKUP_STATUS}" = "SUCCESS" ] && [ "${SYNC_STATUS}" = "SUCCESS" ]; then
  OVERALL="SUCCESS"; EXIT_CODE=0
elif [ "${BACKUP_STATUS}" = "SUCCESS" ]; then
  OVERALL="PARTIAL"; EXIT_CODE=2
else
  OVERALL="FAILED"; EXIT_CODE=1
fi

python3 "${SCRIPT_DIR}/record_job_history.py" \
  --job-id "${JOB_ID}" --job-type "${JOB_TYPE}" \
  --backup-status "${BACKUP_STATUS}" --sync-status "${SYNC_STATUS}" --overall-status "${OVERALL}" \
  --start-ms "${START_MS}" --end-ms "${END_MS}" --duration-ms "${DURATION_MS}" \
  --attempts "${attempt}" --backup-bytes-added "${SIZE_DELTA}"

"${SCRIPT_DIR}/notify.sh" "${OVERALL}" "${JOB_TYPE}" \
  "Job ${JOB_ID}: backup=${BACKUP_STATUS} sync=${SYNC_STATUS} duration=${DURATION_MS}ms attempts=${attempt} bytes_added=${SIZE_DELTA}"

log_info "=== Backup job '${JOB_ID}' finished: ${OVERALL} (${DURATION_MS}ms, exit ${EXIT_CODE}) ==="
exit "${EXIT_CODE}"
