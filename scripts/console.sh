#!/usr/bin/env bash
# OracleResilience — start the Incident Room (web console) on this machine.
# One process: the FastAPI backend serves the API and the web pages
# (static build in backend/console/, made by scripts/build_console.sh).
# No Node.js needed here. First run installs the Python dependencies (~1 min).
# Keep the alert window (scripts/alerting/webhook_receiver.py) open in another
# terminal: it delivers the WhatsApp messages the console shows.
set -euo pipefail
cd "$(dirname "$0")/.."
API_PORT="$(grep -E '^API_PORT=' .env 2>/dev/null | cut -d= -f2)"; API_PORT="${API_PORT:-8001}"
say() { printf '\033[1;36m[console]\033[0m %s\n' "$*"; }

if [ ! -x backend/.venv/bin/uvicorn ]; then
  say "installing backend dependencies (first run only)..."
  rm -rf backend/.venv
  python3 -m venv backend/.venv
  backend/.venv/bin/pip install -q -r backend/requirements.txt
fi
[ -f backend/console/incident/index.html ] || { say "web pages missing in backend/console/ (run scripts/build_console.sh on a machine with Node.js)"; exit 1; }

URL="http://localhost:${API_PORT}/incident/"
say "Incident Room:  ${URL}"
say "sign in with user: $(grep -E '^API_AUTH_USERNAME=' .env | cut -d= -f2)   password: $(grep -E '^API_AUTH_PASSWORD=' .env | cut -d= -f2)"
( sleep 3; command -v explorer.exe >/dev/null 2>&1 && explorer.exe "${URL}" >/dev/null 2>&1 ) &
say "Ctrl+C to stop."
cd backend && exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "${API_PORT}" --log-level warning
