#!/usr/bin/env bash
# Atlas Assurance platform: one command starts the whole "company".
#
#   scripts/platform.sh start    start everything in the background
#   scripts/platform.sh status   what is running
#   scripts/platform.sh logs     follow the watchdog + WhatsApp windows live (Ctrl+C leaves them running)
#   scripts/platform.sh stop     stop everything (Oracle and WhatsApp containers stay up)
#
# Services (all on this machine, nothing exposed outside localhost):
#   customer portal   http://localhost:8080          atlas/app.py         (what customers use)
#   customers         simulated customers            atlas/customers.py   (traffic that never stops)
#   watchdog          checks Oracle every 2 s        scripts/watchdog/watchdog.py
#   alert receiver    pages WhatsApp                 scripts/alerting/webhook_receiver.py
#   ops platform      http://localhost:8001/incident/ backend (admin login, DBA team only)
set -uo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
RUN="${ROOT}/evidence/platform"
mkdir -p "${RUN}"
API_PORT="$(grep -E '^API_PORT=' .env 2>/dev/null | cut -d= -f2)"; API_PORT="${API_PORT:-8001}"
say() { printf '\033[1;36m[platform]\033[0m %s\n' "$*"; }

NAMES=(receiver watchdog portal customers ops)
cmd_of() {
  case "$1" in
    receiver)  echo ".venv/bin/python3 -u scripts/alerting/webhook_receiver.py" ;;
    watchdog)  echo ".venv/bin/python3 -u scripts/watchdog/watchdog.py" ;;
    portal)    echo "backend/.venv/bin/uvicorn atlas.app:app --host 127.0.0.1 --port 8080 --log-level warning" ;;
    customers) echo ".venv/bin/python3 -u atlas/customers.py --portal http://localhost:8080" ;;
    ops)       echo "backend/.venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port ${API_PORT} --log-level warning" ;;
  esac
}
running() { [ -f "${RUN}/$1.pid" ] && kill -0 "$(cat "${RUN}/$1.pid")" 2>/dev/null; }

start() {
  if [ ! -x backend/.venv/bin/uvicorn ]; then
    say "installing the web dependencies (first run only, ~1 min)..."
    rm -rf backend/.venv && python3 -m venv backend/.venv && backend/.venv/bin/pip install -q -r backend/requirements.txt
  fi
  docker inspect -f '{{.State.Running}}' "$(grep -E '^ORACLE_CONTAINER_NAME=' .env | cut -d= -f2)" 2>/dev/null | grep -q true \
    || { say "production Oracle is not running: docker compose up -d db-primary"; exit 1; }
  if grep -qE '^OPENWA_SESSION_ID=.+' .env; then
    docker compose --profile whatsapp up -d openwa >/dev/null 2>&1
    curl -s -m 3 http://127.0.0.1:2785/api/health >/dev/null \
      || say "WhatsApp gateway not answering yet: if it stays so, run: docker compose --profile whatsapp up -d --force-recreate openwa"
  fi
  for n in "${NAMES[@]}"; do
    if running "$n"; then say "$n already running"; continue; fi
    if [ "$n" = receiver ] && curl -s -m 1 -o /dev/null http://127.0.0.1:9099/ 2>/dev/null; then
      say "receiver already open in another window (port 9099): using it"; continue
    fi
    # shellcheck disable=SC2046
    $(command -v setsid) nohup $(cmd_of "$n") >> "${RUN}/$n.log" 2>&1 < /dev/null &
    echo $! > "${RUN}/$n.pid"
    say "started $n (log: evidence/platform/$n.log)"
    [ "$n" = portal ] && sleep 2
  done
  echo
  say "Customer portal : http://localhost:8080        (demo password atlas2026)"
  say "Ops platform    : http://localhost:${API_PORT}/incident/   user $(grep -E '^API_AUTH_USERNAME=' .env | cut -d= -f2)  password $(grep -E '^API_AUTH_PASSWORD=' .env | cut -d= -f2)"
  say "Live windows    : scripts/platform.sh logs"
}

stop() {
  for n in "${NAMES[@]}"; do
    if running "$n"; then kill -- -"$(cat "${RUN}/$n.pid")" 2>/dev/null || kill "$(cat "${RUN}/$n.pid")" 2>/dev/null; say "stopped $n"; fi
    rm -f "${RUN}/$n.pid"
  done
}

status() {
  for n in "${NAMES[@]}"; do
    if running "$n"; then printf '  \033[1;32m●\033[0m %-10s running (pid %s)\n' "$n" "$(cat "${RUN}/$n.pid")"
    else printf '  \033[1;31m●\033[0m %-10s stopped\n' "$n"; fi
  done
}

case "${1:-start}" in
  start) start ;;
  stop) stop ;;
  restart) stop; sleep 1; start ;;
  status) status ;;
  logs) tail -n 20 -F "${RUN}/watchdog.log" "${RUN}/receiver.log" ;;
  *) echo "usage: $0 start|stop|restart|status|logs"; exit 2 ;;
esac
