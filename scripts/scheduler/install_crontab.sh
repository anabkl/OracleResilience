#!/usr/bin/env bash
# Idempotently install (or remove) OracleResilience's cron schedule into
# the current user's crontab — never touching any other job already there.
#
# Safe to re-run: the block below is delimited by two marker comments, and
# is replaced wholesale (not appended) on every run, so re-running this
# never duplicates entries.
#
# Usage:
#   scripts/scheduler/install_crontab.sh            # install / update
#   scripts/scheduler/install_crontab.sh --remove   # remove only our block
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SCHEDULE_FILE="${REPO_ROOT}/scheduler/crontab.oracleresilience"
BEGIN_MARKER="# >>> OracleResilience managed block — do not edit by hand, see scheduler/crontab.oracleresilience >>>"
END_MARKER="# <<< OracleResilience managed block <<<"

current="$(crontab -l 2>/dev/null || true)"

# Strip any existing managed block (idempotency: re-running replaces, never duplicates).
stripped="$(awk -v b="${BEGIN_MARKER}" -v e="${END_MARKER}" '
  $0 == b { skip = 1; next }
  $0 == e { skip = 0; next }
  !skip { print }
' <<<"${current}")"

if [[ "${1:-}" == "--remove" ]]; then
  printf '%s\n' "${stripped}" | crontab -
  echo "Removed the OracleResilience block from your crontab (everything else preserved)."
  exit 0
fi

[[ -f "${SCHEDULE_FILE}" ]] || { echo "Missing ${SCHEDULE_FILE}" >&2; exit 1; }

block="$(sed "s|__OR_REPO__|${REPO_ROOT}|" "${SCHEDULE_FILE}")"

{
  printf '%s\n' "${stripped}"
  echo "${BEGIN_MARKER}"
  printf '%s\n' "${block}"
  echo "${END_MARKER}"
} | crontab -

echo "Installed/updated the OracleResilience cron schedule (your other crontab entries are untouched)."
echo "Verify with: crontab -l"
