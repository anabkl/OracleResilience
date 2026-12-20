#!/usr/bin/env bash
# One-time WhatsApp on-call setup. Usage: scripts/alerting/setup_whatsapp.sh <manager_number> [...]
set -euo pipefail
cd "$(dirname "$0")/../.."
PY=python3; [ -x .venv/bin/python3 ] && PY=.venv/bin/python3
exec "$PY" scripts/alerting/setup_whatsapp.py "$@"
