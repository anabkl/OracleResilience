#!/usr/bin/env bash
# OracleResilience — start/stop/status/logs for the backend + frontend dev
# processes (the Makefile's start/stop/status/logs targets all call this).
#
# Deliberately does NOT touch oracle-free or db-recovery: those are Oracle
# containers holding real, persistent data, and this project's own rule
# is that nothing routine ever stops/removes them implicitly (CLAUDE.md
# rule 2/4; "no normal stop or cleanup command should remove persistent
# Oracle data"). Stopping/starting the database itself is always a
# separate, explicit, logged action — see scripts/setup/db_control.sh.
#
# PID files and logs live under .run/ (gitignored, recreated as needed —
# nothing here is state that needs to survive a fresh clone).
#
# Usage: scripts/setup/service_control.sh <start|stop|status|logs> [service] [--follow]
set -Eeuo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RUN_DIR="${REPO_ROOT}/.run"
mkdir -p "${RUN_DIR}"
# shellcheck source=../lib/common.sh
source "${REPO_ROOT}/scripts/lib/common.sh"
load_env 2>/dev/null || true

BACKEND_PID_FILE="${RUN_DIR}/backend.pid"
FRONTEND_PID_FILE="${RUN_DIR}/frontend.pid"
BACKEND_LOG="${RUN_DIR}/backend.log"
FRONTEND_LOG="${RUN_DIR}/frontend.log"
API_PORT="${API_PORT:-8001}"
FRONTEND_MODE="${FRONTEND_MODE:-dev}"   # dev (next dev) or prod (next build && next start)

is_alive() {
  local pid_file="$1"
  [ -f "${pid_file}" ] && kill -0 "$(cat "${pid_file}")" 2>/dev/null
}

start_backend() {
  if is_alive "${BACKEND_PID_FILE}"; then
    echo "[service] backend already running (pid $(cat "${BACKEND_PID_FILE}"))"
    return 0
  fi
  [ -x "${REPO_ROOT}/backend/.venv/bin/uvicorn" ] || { echo "[service] backend venv missing — run: make setup" >&2; return 1; }
  echo "[service] starting backend on :${API_PORT} (log: ${BACKEND_LOG})..."
  ( cd "${REPO_ROOT}/backend" && set -a && source "${REPO_ROOT}/.env" && set +a && \
    exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "${API_PORT}" ) \
    > "${BACKEND_LOG}" 2>&1 &
  echo $! > "${BACKEND_PID_FILE}"
  disown
  sleep 1
  if is_alive "${BACKEND_PID_FILE}"; then
    echo "[service] backend started (pid $(cat "${BACKEND_PID_FILE}"))"
  else
    echo "[service] backend failed to start — see ${BACKEND_LOG}" >&2
    return 1
  fi
}

start_frontend() {
  if is_alive "${FRONTEND_PID_FILE}"; then
    echo "[service] frontend already running (pid $(cat "${FRONTEND_PID_FILE}"))"
    return 0
  fi
  [ -d "${REPO_ROOT}/frontend/node_modules" ] || { echo "[service] frontend deps missing — run: make setup" >&2; return 1; }
  if [ "${FRONTEND_MODE}" = "prod" ]; then
    echo "[service] building frontend for production..."
    ( cd "${REPO_ROOT}/frontend" && npm run build ) || { echo "[service] production build failed" >&2; return 1; }
    echo "[service] starting frontend (production) on :3000 (log: ${FRONTEND_LOG})..."
    ( cd "${REPO_ROOT}/frontend" && exec npm run start ) > "${FRONTEND_LOG}" 2>&1 &
  else
    echo "[service] starting frontend (dev) on :3000 (log: ${FRONTEND_LOG})..."
    ( cd "${REPO_ROOT}/frontend" && exec npm run dev ) > "${FRONTEND_LOG}" 2>&1 &
  fi
  echo $! > "${FRONTEND_PID_FILE}"
  disown
  sleep 1
  if is_alive "${FRONTEND_PID_FILE}"; then
    echo "[service] frontend started (pid $(cat "${FRONTEND_PID_FILE}"))"
  else
    echo "[service] frontend failed to start — see ${FRONTEND_LOG}" >&2
    return 1
  fi
}

stop_one() {
  local name="$1" pid_file="$2"
  if is_alive "${pid_file}"; then
    local pid
    pid="$(cat "${pid_file}")"
    echo "[service] stopping ${name} (pid ${pid})..."
    kill "${pid}" 2>/dev/null || true
    for _ in $(seq 1 10); do
      kill -0 "${pid}" 2>/dev/null || break
      sleep 0.5
    done
    kill -9 "${pid}" 2>/dev/null || true
    rm -f "${pid_file}"
  else
    echo "[service] ${name} not running"
    rm -f "${pid_file}"
  fi
}

status_one() {
  local name="$1" pid_file="$2" port="$3"
  if is_alive "${pid_file}"; then
    echo "  ${name}: running (pid $(cat "${pid_file}"), http://127.0.0.1:${port})"
  else
    echo "  ${name}: stopped"
  fi
}

CMD="${1:-}"
SERVICE="${2:-all}"

case "${CMD}" in
  start)
    [ "${SERVICE}" = "frontend" ] || start_backend
    [ "${SERVICE}" = "backend" ] || start_frontend
    echo "[service] Note: oracle-free / db-recovery are never touched by this command."
    ;;
  stop)
    [ "${SERVICE}" = "frontend" ] || stop_one "backend" "${BACKEND_PID_FILE}"
    [ "${SERVICE}" = "backend" ] || stop_one "frontend" "${FRONTEND_PID_FILE}"
    echo "[service] Note: oracle-free / db-recovery are never touched by this command."
    ;;
  status)
    echo "OracleResilience — service status"
    status_one "backend " "${BACKEND_PID_FILE}" "${API_PORT}"
    status_one "frontend" "${FRONTEND_PID_FILE}" "3000"
    if docker ps --format '{{.Names}}' 2>/dev/null | grep -qx "${ORACLE_CONTAINER_NAME:-oracle-free}"; then
      echo "  oracle-free: running"
    else
      echo "  oracle-free: stopped (or not present)"
    fi
    ;;
  logs)
    FOLLOW_FLAG="${3:-}"
    if [ "${SERVICE}" = "backend" ]; then
      [ "${FOLLOW_FLAG}" = "--follow" ] && tail -f "${BACKEND_LOG}" || tail -n 100 "${BACKEND_LOG}"
    elif [ "${SERVICE}" = "frontend" ]; then
      [ "${FOLLOW_FLAG}" = "--follow" ] && tail -f "${FRONTEND_LOG}" || tail -n 100 "${FRONTEND_LOG}"
    else
      echo "=== backend (last 50 lines) ==="; tail -n 50 "${BACKEND_LOG}" 2>/dev/null || echo "(no log yet)"
      echo "=== frontend (last 50 lines) ==="; tail -n 50 "${FRONTEND_LOG}" 2>/dev/null || echo "(no log yet)"
    fi
    ;;
  *)
    echo "Usage: $0 <start|stop|status|logs> [backend|frontend] [--follow]" >&2
    exit 2
    ;;
esac
