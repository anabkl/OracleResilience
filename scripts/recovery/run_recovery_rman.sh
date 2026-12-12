#!/bin/bash
# OracleResilience — runs a single RMAN command file (from rman/recovery/)
# against the on-demand `db-recovery` sandbox container, connected OS-
# authenticated as `/ as sysdba` (db-recovery is a disposable DR sandbox,
# not subject to the least-privilege SYSBACKUP scoping used against the
# live oracle-free — see CLAUDE.md rule 8). SET DBID / RESTORE CONTROLFILE
# on a NOMOUNT instance also genuinely requires SYSDBA.
#
# Same &1/&2/... host-side substitution as scripts/backup/run_rman.sh,
# and for the same reason: RMAN's own `@file arg1 arg2` syntax reliably
# mis-parses over piped (non-tty) stdin as soon as an argument contains a
# `/` (hit again, independently, during Scenario A — see
# evidence/logs/dr-lab/scenario_a_attempt1_syntax_bug.log). db-recovery
# does bind-mount ./rman read-only, but the substituted file still has to
# be written somewhere writable, so this copies into /tmp exactly like the
# oracle-free wrapper does, for one consistent pattern across both.
#
# Usage: scripts/recovery/run_recovery_rman.sh <rman-file-relative-to-repo-root> [arg...]
# Example: scripts/recovery/run_recovery_rman.sh rman/recovery/restore_full_database.rman 1514744599 /backups/secondary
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

CONTAINER="oracleresilience-db-recovery"
require_container_running "${CONTAINER}"

JOB_NAME="recovery_rman_$(basename "${RMAN_FILE_REL}" .rman)"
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

log_info "Running RMAN (${RMAN_FILE_REL}) as / AS SYSDBA against ${CONTAINER}..."
docker exec -i "${CONTAINER}" bash -c "rman <<RMANEOF
connect target /
@${REMOTE_PATH}
exit
RMANEOF"

log_info "Recovery RMAN job '${JOB_NAME}' finished."
