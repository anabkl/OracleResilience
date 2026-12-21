#!/bin/bash
# OracleResilience — installs the backup schedule into the current user's
# crontab, with this checkout's real path substituted (no hardcoded path).
#
# Idempotent: removes any previous OracleResilience block before adding the
# new one, and never touches other crontab lines.
#
# Usage:
#   scripts/install_cron.sh            # production schedule (scheduler/crontab.oracleresilience)
#   scripts/install_cron.sh --demo     # compressed schedule for a 1-2 hour evidence run
#   scripts/install_cron.sh --remove   # uninstall
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODE="${1:-prod}"
BEGIN="# >>> OracleResilience >>>"
END="# <<< OracleResilience <<<"

command -v crontab >/dev/null || { echo "crontab not found (Ubuntu/WSL: sudo apt install -y cron && sudo service cron start)"; exit 1; }

current="$(crontab -l 2>/dev/null | sed "/${BEGIN}/,/${END}/d" || true)"

if [ "${MODE}" = "--remove" ]; then
  printf '%s\n' "${current}" | crontab -
  echo "OracleResilience schedule removed."
  exit 0
fi

case "${MODE}" in
  --demo) SRC="${ROOT}/scheduler/crontab.demo" ;;
  *)      SRC="${ROOT}/scheduler/crontab.oracleresilience" ;;
esac

block="$(grep -vE '^\s*(#|$)|^OR_REPO=' "${SRC}" | sed "s#\"\$OR_REPO\"#\"${ROOT}\"#g")"
{
  printf '%s\n' "${current}"
  echo "${BEGIN}"
  echo "PATH=/usr/local/bin:/usr/bin:/bin"
  printf '%s\n' "${block}"
  echo "${END}"
} | sed '/./,$!d' | crontab -

echo "Installed schedule from $(basename "${SRC}"):"
crontab -l | sed -n "/${BEGIN}/,/${END}/p"
if command -v service >/dev/null && ! pgrep -x cron >/dev/null; then
  echo "NOTE: cron daemon is not running. Start it with: sudo service cron start"
fi
