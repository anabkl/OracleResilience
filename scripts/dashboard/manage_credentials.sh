#!/usr/bin/env bash
# Local-only dashboard credential management for OracleResilience.
#
# Run this yourself, in your own terminal, on the machine running the
# backend. Its output is never meant to be pasted back into a chat
# session, a commit message, a log file, or a Pull Request — that is
# exactly the exposure this script exists to avoid. Claude Code never
# runs the "show"/"reset" paths of this script itself (doing so would put
# the credential in its own transcript); it may only run --check.
#
# Usage:
#   scripts/dashboard/manage_credentials.sh show    # print the current username/password
#   scripts/dashboard/manage_credentials.sh reset   # generate and store a new random password, print it once
#   scripts/dashboard/manage_credentials.sh --check # verify .env has both fields set, without printing them
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ENV_FILE="$REPO_ROOT/.env"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "No .env found at $ENV_FILE — copy .env.example to .env first." >&2
  exit 1
fi

get_value() {
  # Last matching line wins, matching how shell/dotenv loaders behave.
  grep -E "^$1=" "$ENV_FILE" | tail -n1 | cut -d= -f2-
}

case "${1:-}" in
  show)
    user="$(get_value API_AUTH_USERNAME)"
    pass="$(get_value API_AUTH_PASSWORD)"
    echo "Dashboard username: $user"
    echo "Dashboard password: $pass"
    echo
    echo "Do not paste this output anywhere outside your own browser's login form."
    ;;
  reset)
    new_pass="$(openssl rand -hex 24)"
    tmp_file="$(mktemp)"
    awk -v newpass="$new_pass" '
      BEGIN { done = 0 }
      /^API_AUTH_PASSWORD=/ { print "API_AUTH_PASSWORD=" newpass; done = 1; next }
      { print }
      END { if (!done) print "API_AUTH_PASSWORD=" newpass }
    ' "$ENV_FILE" > "$tmp_file"
    mv "$tmp_file" "$ENV_FILE"
    echo "New dashboard password: $new_pass"
    echo
    echo "Restart the backend to pick it up:"
    echo "  pkill -f 'uvicorn app.main:app'"
    echo "  cd $REPO_ROOT/backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8001 &"
    echo
    echo "Do not paste this output anywhere outside your own browser's login form."
    ;;
  --check)
    user_set="no"; pass_set="no"
    [[ -n "$(get_value API_AUTH_USERNAME)" ]] && user_set="yes"
    [[ -n "$(get_value API_AUTH_PASSWORD)" ]] && pass_set="yes"
    echo "API_AUTH_USERNAME set: $user_set"
    echo "API_AUTH_PASSWORD set: $pass_set"
    ;;
  *)
    echo "Usage: $0 {show|reset|--check}" >&2
    exit 1
    ;;
esac
