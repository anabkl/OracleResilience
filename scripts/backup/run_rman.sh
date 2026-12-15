#!/bin/bash
# OracleResilience — runs a single RMAN command file (from rman/config/,
# rman/backup/, or rman/validation/) against the live `oracle-free`
# container, connected as C##BACKUP_OPERATOR AS SYSBACKUP (never SYSDBA).
#
# oracle-free has no bind-mounted volumes, so the .rman file is copied in
# via `docker cp` to a throwaway path. &1/&2/... substitution variables are
# resolved on the host side (regex replace) before copying, rather than
# relying on RMAN's own `@file arg1 arg2` mechanism — that was tried first
# and reliably mis-parsed when the script is fed over a piped (non-tty)
# stdin, breaking on the first argument containing a `/`. Pre-substituting
# avoids the ambiguity entirely and is just as auditable (the substituted
# file is what actually ran). The SYSBACKUP password is passed to the
# container only via `docker exec -e`, expanded by the shell *inside* the
# container when building the heredoc fed to `rman` — it never appears in
# this script's own argv or in any host-side log line.
#
# This script is intentionally separate from, and reused by, the full
# backup-job orchestration built in scripts/scheduler/ (preflight checks,
# manifests, retries, notifications) — this file only does the one thing:
# connect and run one command file, successfully or not.
#
# Usage: scripts/backup/run_rman.sh <rman-file-relative-to-repo-root> [arg...]
# Example: scripts/backup/run_rman.sh rman/backup/level0_full.rman "$BACKUP_PRIMARY_PATH"
set -Eeuo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"

load_env

[ "$#" -ge 1 ] || die "Usage: $0 <rman-file> [arg...]"
RMAN_FILE_REL="$1"; shift
RMAN_ARGS=("$@")

RMAN_FILE_LOCAL="${ORACLERESILIENCE_ROOT}/${RMAN_FILE_REL}"
[ -f "${RMAN_FILE_LOCAL}" ] || die "RMAN command file not found: ${RMAN_FILE_LOCAL}"

CONTAINER="${ORACLE_CONTAINER_NAME:-oracle-free}"
BACKUP_USER="${BACKUP_OPERATOR_USER:?BACKUP_OPERATOR_USER must be set in .env}"
BACKUP_PASSWORD="${BACKUP_OPERATOR_PASSWORD:?BACKUP_OPERATOR_PASSWORD must be set in .env}"

require_container_running "${CONTAINER}"

JOB_NAME="rman_$(basename "${RMAN_FILE_REL}" .rman)"

# crosscheck_and_cleanup.rman is the one RMAN operation here that mutates
# catalog state (CROSSCHECK can mark a piece EXPIRED; DELETE then removes
# its record) based on what it currently sees on disk — running it
# concurrently with an in-progress backup/sync is exactly the race that
# can produce a false "not found" verdict against a piece another job is
# still writing. Every other .rman file here is either read-only
# (validation/diagnostics) or already serialized by its own per-file lock
# below, so only this one also takes the shared pipeline lock.
if [ "${JOB_NAME}" = "rman_crosscheck_and_cleanup" ]; then
  acquire_pipeline_lock
fi

acquire_lock "${JOB_NAME}"

SUBSTITUTED_LOCAL="${LOG_DIR}/.rman_tmp_$(basename "${RMAN_FILE_REL}").$$"
python3 - "${RMAN_FILE_LOCAL}" "${SUBSTITUTED_LOCAL}" "${RMAN_ARGS[@]:-}" <<'PYEOF'
import re, sys
src, dst, args = sys.argv[1], sys.argv[2], sys.argv[3:]
text = open(src).read()
def repl(m):
    idx = int(m.group(1)) - 1
    if idx >= len(args):
        sys.exit(f"RMAN file references &{m.group(1)} but only {len(args)} argument(s) were given")
    return args[idx]
text = re.sub(r"&(\d+)", repl, text)
open(dst, "w").write(text)
PYEOF
register_cleanup "rm -f '${SUBSTITUTED_LOCAL}'"

REMOTE_PATH="/tmp/oracleresilience_$(basename "${RMAN_FILE_REL}")"
log_info "Copying ${RMAN_FILE_REL} (substituted: ${RMAN_ARGS[*]:-none}) into ${CONTAINER}:${REMOTE_PATH}..."
docker cp "${SUBSTITUTED_LOCAL}" "${CONTAINER}:${REMOTE_PATH}"
register_cleanup "docker exec '${CONTAINER}' rm -f '${REMOTE_PATH}' 2>/dev/null || true"

log_info "Running RMAN (${RMAN_FILE_REL}) as ${BACKUP_USER} AS SYSBACKUP..."
docker exec -i -e BACKUP_OPERATOR_USER="${BACKUP_USER}" -e BACKUP_OPERATOR_PASSWORD="${BACKUP_PASSWORD}" "${CONTAINER}" \
  bash -c "rman <<RMANEOF
connect target \"\${BACKUP_OPERATOR_USER}/\${BACKUP_OPERATOR_PASSWORD} AS SYSBACKUP\"
@${REMOTE_PATH}
exit
RMANEOF"

log_info "RMAN job '${JOB_NAME}' finished."
