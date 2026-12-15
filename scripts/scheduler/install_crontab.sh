#!/usr/bin/env bash
# Idempotently install (or remove) OracleResilience's cron schedule into
# the current user's crontab — never touching any other job already there.
#
# Safe to re-run: the block below is delimited by two marker comments, and
# is replaced wholesale (not appended) on every run, so re-running this
# never duplicates entries.
#
# **Legacy migration:** an earlier version of this project's own docs
# suggested a manual `crontab -l >> ...; crontab ...` install, before this
# marker-based script existed. A real crontab installed that way has no
# markers at all, so simply replacing "the managed block" would leave
# those legacy lines untouched and ADD a second, marker-wrapped copy on
# top — both running the same jobs at overlapping times. This script
# detects and removes any pre-existing, unmarked OracleResilience lines
# (matched narrowly: an `OR_REPO=` assignment, or any line invoking
# `scripts/backup/run_backup_job.sh`, plus the contiguous `#`-comment
# block immediately above such a line — this repo's own generated
# header) before installing the managed block, every run. This can never
# misfire on an unrelated job: nothing outside this project would ever
# reference run_backup_job.sh or OR_REPO=.
#
# Usage:
#   scripts/scheduler/install_crontab.sh             # install / update
#   scripts/scheduler/install_crontab.sh --preview   # show the exact diff, write nothing
#   scripts/scheduler/install_crontab.sh --remove    # remove our block (and any legacy lines)
#
# Rollback: every real write first saves your crontab exactly as it was
# to evidence/cron_backups/crontab_<timestamp>.bak — restore any of them
# with `crontab <path>`.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SCHEDULE_FILE="${REPO_ROOT}/scheduler/crontab.oracleresilience"
BEGIN_MARKER="# >>> OracleResilience managed block — do not edit by hand, see scheduler/crontab.oracleresilience >>>"
END_MARKER="# <<< OracleResilience managed block <<<"
BACKUP_DIR="${REPO_ROOT}/evidence/cron_backups"

current="$(crontab -l 2>/dev/null || true)"

# Pass 1: strip any existing managed block (idempotency: re-running
# replaces, never duplicates).
without_managed_block="$(awk -v b="${BEGIN_MARKER}" -v e="${END_MARKER}" '
  $0 == b { skip = 1; next }
  $0 == e { skip = 0; next }
  !skip { print }
' <<<"${current}")"

# Pass 2: strip legacy, unmarked OracleResilience lines and their
# immediately-preceding comment/blank-line header (see the migration
# note above). Blank lines are buffered too, not just comments — this
# repo's generated header is always followed by a blank line before
# OR_REPO=, so without buffering blanks as well, that blank line breaks
# the "immediately preceding" match and the header survives untouched.
stripped="$(awk '
  /^OR_REPO=/ || /scripts\/backup\/run_backup_job\.sh/ {
    # Drop this line and every buffered comment/blank line directly above it.
    buffer_count = 0
    next
  }
  /^#/ || /^[ \t]*$/ {
    buffer[buffer_count++] = $0
    next
  }
  {
    for (i = 0; i < buffer_count; i++) print buffer[i]
    buffer_count = 0
    print
  }
  END {
    for (i = 0; i < buffer_count; i++) print buffer[i]
  }
' <<<"${without_managed_block}")"

removed_legacy_lines="$(comm -23 <(printf '%s\n' "${without_managed_block}" | LC_ALL=C sort) \
                                  <(printf '%s\n' "${stripped}" | LC_ALL=C sort) 2>/dev/null || true)"

backup_crontab() {
  mkdir -p "${BACKUP_DIR}"
  local ts
  ts="$(date -u +%Y%m%dT%H%M%SZ)"
  local path="${BACKUP_DIR}/crontab_${ts}.bak"
  printf '%s\n' "${current}" > "${path}"
  echo "Backed up your crontab exactly as it was before this change to: ${path}"
  echo "Rollback: crontab ${path}"
}

if [[ "${1:-}" == "--preview" ]]; then
  if [[ -n "${removed_legacy_lines}" ]]; then
    echo "Would remove these legacy, unmarked OracleResilience lines (installed before the"
    echo "marker system existed — leaving them would duplicate every job):"
    echo "${removed_legacy_lines}" | sed 's/^/  - /'
  else
    echo "No legacy, unmarked OracleResilience lines found."
  fi
  echo
  echo "Would install/refresh the managed block from ${SCHEDULE_FILE}."
  echo "Nothing written — this was a preview only (--preview). Re-run without a flag to apply."
  exit 0
fi

if [[ "${1:-}" == "--remove" ]]; then
  backup_crontab
  printf '%s\n' "${stripped}" | crontab -
  echo "Removed the OracleResilience block (and any legacy unmarked lines) from your crontab."
  echo "Everything else you had is preserved."
  exit 0
fi

[[ -f "${SCHEDULE_FILE}" ]] || { echo "Missing ${SCHEDULE_FILE}" >&2; exit 1; }

if [[ -n "${removed_legacy_lines}" ]]; then
  echo "Removing these legacy, unmarked OracleResilience lines before installing the managed block:"
  echo "${removed_legacy_lines}" | sed 's/^/  - /'
fi

backup_crontab

block="$(sed "s|__OR_REPO__|${REPO_ROOT}|" "${SCHEDULE_FILE}")"

{
  printf '%s\n' "${stripped}"
  echo "${BEGIN_MARKER}"
  printf '%s\n' "${block}"
  echo "${END_MARKER}"
} | crontab -

echo "Installed/updated the OracleResilience cron schedule (your other crontab entries are untouched)."
echo "Verify with: crontab -l"
