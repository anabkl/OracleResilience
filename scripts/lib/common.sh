#!/bin/bash
# OracleResilience — shared Bash framework sourced by every orchestration
# script in scripts/ and scheduler/. Pure helpers only: no RMAN/SQL logic
# lives here (see .claude/skills/oracle-rman-engineering/SKILL.md for why
# that separation is enforced).
#
# Usage: source "$(dirname "${BASH_SOURCE[0]}")/../lib/common.sh"

set -Eeuo pipefail

ORACLERESILIENCE_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LOG_DIR="${ORACLERESILIENCE_ROOT}/evidence/logs"
mkdir -p "${LOG_DIR}"

# --- logging -----------------------------------------------------------
_log() {
  local level="$1"; shift
  printf '%s [%s] %s\n' "$(date -u +'%Y-%m-%dT%H:%M:%S.%3NZ')" "${level}" "$*"
}
log_info()  { _log "INFO"  "$*"; }
log_warn()  { _log "WARN"  "$*" >&2; }
log_error() { _log "ERROR" "$*" >&2; }

die() {
  log_error "$*"
  exit 1
}

# --- env loading ---------------------------------------------------------
# Loads OracleResilience/.env without leaking it into the parent shell's
# exported vars beyond this process (set -a scopes to this script's forked
# subshell callers too, which is the intended behavior for orchestration).
load_env() {
  local env_file="${ORACLERESILIENCE_ROOT}/.env"
  [ -f "${env_file}" ] || die "Missing ${env_file} — copy .env.example to .env and fill in real values first."
  # Preserve an already-exported ORACLE_CONTAINER_NAME/ORACLE_HOST_PORT
  # across the source below — scripts/setup/setup_standalone.sh (Mode B)
  # exports these to point every shared script at db-standalone instead
  # of oracle-free, and a plain `source .env` would otherwise clobber
  # that override with .env's own Mode-A default (hit for real while
  # building Mode B).
  local _preserve_container="${ORACLE_CONTAINER_NAME:-}"
  local _preserve_port="${ORACLE_HOST_PORT:-}"
  set -a
  # shellcheck disable=SC1090
  source "${env_file}"
  set +a
  # NOTE: under `set -e`, "[ -n "$x" ] && y=1" aborts the whole script
  # when the test is false (no override to preserve) — the `&&` makes
  # the test's own failure the compound command's exit status. Hit this
  # for real: every Mode-A script with no override set silently died
  # right here. `if` makes the test's result a branch, not a script
  # exit, regardless of which way it goes.
  if [ -n "${_preserve_container}" ]; then
    ORACLE_CONTAINER_NAME="${_preserve_container}"
  fi
  if [ -n "${_preserve_port}" ]; then
    ORACLE_HOST_PORT="${_preserve_port}"
  fi
}

# --- cleanup registration --------------------------------------------------
# Multiple parts of a script (lock release, removing a temp file copied into
# a container, etc.) each need to run on exit. A single `trap ... EXIT`
# would silently replace any earlier one, so every cleanup step is
# registered here instead and run together by one trap set once below.
# A trap handler's own exit status becomes the script's exit status under
# `set -e`, so this must capture the real exit status before running
# anything (every cleanup statement is `|| true`-guarded) and explicitly
# return it at the end — otherwise a successful script with an empty
# cleanup list reports failure just from `[ -n "" ]` evaluating false.
_CLEANUP_CMDS=()
register_cleanup() { _CLEANUP_CMDS+=("$1"); }
_run_cleanup() {
  local cmd
  local exit_status=$?
  for cmd in "${_CLEANUP_CMDS[@]:-}"; do
    if [ -n "${cmd}" ]; then
      eval "${cmd}" || true
    fi
  done
  return "${exit_status}"
}
trap _run_cleanup EXIT

# --- locking (prevents overlapping RMAN/job runs) -------------------------
# Portable mkdir-based lock: works under the stock macOS bash 3.2 (no
# `exec {fd}>...` auto-allocation) and without `flock`, which macOS does not
# ship. `mkdir` is atomic on every POSIX filesystem, so this is race-free.
LOCK_DIR="${ORACLERESILIENCE_ROOT}/evidence/.locks"
mkdir -p "${LOCK_DIR}"

# acquire_lock <job_name> — fails fast (does not block) if another instance
# of the same job is already running. A lock held by a process that is no
# longer alive is detected and reclaimed automatically (stale-lock
# recovery). The lock is released on process exit via the trap below.
acquire_lock() {
  local job_name="$1"
  local lock_path="${LOCK_DIR}/${job_name}.lockdir"
  local pid_file="${lock_path}/pid"

  if ! mkdir "${lock_path}" 2>/dev/null; then
    local held_pid=""
    [ -f "${pid_file}" ] && held_pid="$(cat "${pid_file}" 2>/dev/null || true)"
    if [ -n "${held_pid}" ] && kill -0 "${held_pid}" 2>/dev/null; then
      die "Job '${job_name}' is already running (pid ${held_pid}, lock: ${lock_path}). Refusing to start a concurrent run."
    fi
    log_warn "Found stale lock for '${job_name}' (pid ${held_pid:-unknown} not running) — reclaiming."
    rm -rf "${lock_path}"
    mkdir "${lock_path}" || die "Could not reclaim stale lock at ${lock_path}."
  fi

  echo "$$" > "${pid_file}"
  register_cleanup "rm -rf '${lock_path}'"
  log_info "Acquired lock for job '${job_name}' (pid $$)."
}

# acquire_pipeline_lock — the single shared lock covering every operation
# that reads or writes RMAN's catalog or the secondary manifest: backup
# jobs, secondary-copy sync, fresh verification, and retention cleanup.
# Concurrent access across these is a genuine correctness risk, not just a
# performance concern — a CROSSCHECK (or REPORT OBSOLETE) running against
# a backup piece a concurrent job is still writing can produce a false
# "not found"/obsolete verdict that then gets a real, still-needed catalog
# record deleted. See docs/runbooks/11-storage-dashboard-hardening.md for
# a real instance of exactly this class of metadata loss investigated on
# 2026-12-15.
#
# Reentrant: a child process that inherits
# ORACLERESILIENCE_PIPELINE_LOCK_HELD=1 from a parent that already holds
# this lock skips re-acquiring it — acquire_lock's mkdir would otherwise
# see its own still-alive parent holding the directory and incorrectly
# report a conflicting concurrent run.
PIPELINE_LOCK_NAME="oracleresilience_backup_pipeline"
acquire_pipeline_lock() {
  if [ "${ORACLERESILIENCE_PIPELINE_LOCK_HELD:-0}" = "1" ]; then
    log_info "Pipeline lock already held by a parent process — not re-acquiring."
    return 0
  fi
  acquire_lock "${PIPELINE_LOCK_NAME}"
  export ORACLERESILIENCE_PIPELINE_LOCK_HELD=1
}

# --- container helpers -----------------------------------------------------
container_running() {
  local name="$1"
  docker ps --filter "name=^${name}$" --filter "status=running" --format '{{.Names}}' | grep -qx "${name}"
}

require_container_running() {
  local name="$1"
  container_running "${name}" || die "Container '${name}' is not running. Start it first (docker compose up -d <service>)."
}

# docker_sqlplus <container> <connect_as> <args...> <script_path_in_container>
# connect_as examples: "/ as sysdba", "insurance_app/${APP_SCHEMA_PASSWORD}@//localhost:1521/FREEPDB1"
docker_exec_sqlplus() {
  local container="$1"; shift
  local connect_as="$1"; shift
  docker exec -i "${container}" sqlplus -s "${connect_as}" "$@"
}

# --- timing helpers (used by measurement scripts) -------------------------
now_epoch_ms() { python3 -c 'import time; print(int(time.time()*1000))'; }
