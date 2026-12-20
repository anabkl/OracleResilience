#!/usr/bin/env bash
# OracleResilience — environment prerequisite checks ("make doctor").
#
# Pure diagnostics: never installs, modifies, or deletes anything. Safe to
# run at any time, in any state, before .env even exists. Exits non-zero
# only if something would actually block setup/startup — everything else
# is a warning.
#
# Usage: scripts/setup/doctor.sh
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
FAIL=0
WARN=0

pass() { printf "  \033[32m[ok]\033[0m   %s\n" "$1"; }
warn() { printf "  \033[33m[warn]\033[0m %s\n" "$1"; WARN=$((WARN + 1)); }
fail() { printf "  \033[31m[fail]\033[0m %s\n" "$1"; FAIL=$((FAIL + 1)); }

echo "OracleResilience — environment doctor"
echo "Repo root: ${REPO_ROOT}"
echo

# --- Docker -------------------------------------------------------------
echo "Docker"
if command -v docker >/dev/null 2>&1; then
  if docker info >/dev/null 2>&1; then
    DOCKER_VERSION="$(docker --version 2>/dev/null)"
    pass "Docker is installed and running (${DOCKER_VERSION})"
  else
    fail "Docker is installed but not running — start Docker Desktop (or the daemon) first"
  fi
else
  fail "Docker not found on PATH — required for oracle-free / db-recovery (https://docs.docker.com/get-docker/)"
fi

if docker compose version >/dev/null 2>&1; then
  pass "Docker Compose plugin available ($(docker compose version --short 2>/dev/null))"
else
  fail "docker compose (v2 plugin) not found — required for the recovery-sandbox and standalone-install profiles"
fi

# --- Python ---------------------------------------------------------------
echo
echo "Python"
if command -v python3 >/dev/null 2>&1; then
  PY_VERSION="$(python3 -c 'import sys; print(".".join(map(str, sys.version_info[:3])))')"
  PY_MAJOR="$(python3 -c 'import sys; print(sys.version_info[0])')"
  PY_MINOR="$(python3 -c 'import sys; print(sys.version_info[1])')"
  if [ "${PY_MAJOR}" -gt 3 ] || { [ "${PY_MAJOR}" -eq 3 ] && [ "${PY_MINOR}" -ge 10 ]; }; then
    pass "python3 ${PY_VERSION} (>= 3.10 required by python-oracledb thin mode + modern typing)"
  else
    fail "python3 ${PY_VERSION} found, but >= 3.10 is required"
  fi
else
  fail "python3 not found on PATH — required for the backend, data generator, and measurement scripts"
fi

# --- Node -------------------------------------------------------------
echo
echo "Node.js"
if command -v node >/dev/null 2>&1; then
  NODE_VERSION="$(node --version)"
  NODE_MAJOR="$(node -e 'console.log(process.versions.node.split(".")[0])')"
  if [ "${NODE_MAJOR}" -ge 20 ]; then
    pass "node ${NODE_VERSION} (>= 20 required by Next.js 16)"
  else
    fail "node ${NODE_VERSION} found, but >= 20 is required by Next.js 16"
  fi
else
  fail "node not found on PATH — required for the frontend (https://nodejs.org/)"
fi
if command -v npm >/dev/null 2>&1; then
  pass "npm $(npm --version)"
else
  fail "npm not found on PATH"
fi

# --- Disk space -------------------------------------------------------------
echo
echo "Disk space"
AVAIL_KB="$(df -Pk "${REPO_ROOT}" | awk 'NR==2 {print $4}')"
AVAIL_GB=$((AVAIL_KB / 1024 / 1024))
if [ "${AVAIL_GB}" -ge 20 ]; then
  pass "${AVAIL_GB} GB free on the volume holding this checkout (budget: ~20 GB, see docs/architecture/environment.md)"
elif [ "${AVAIL_GB}" -ge 3 ]; then
  warn "${AVAIL_GB} GB free — below the documented ~20 GB budget. Fine for re-running setup against an already-configured oracle-free; too little margin for a fresh Oracle image pull (Mode B) or sustained backup growth — see scripts/setup/cleanup_inventory.sh"
else
  fail "${AVAIL_GB} GB free — too little for anything further to run safely"
fi

# --- Memory (Docker Desktop VM, where relevant) -----------------------------
echo
echo "Memory"
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  MEM_BYTES="$(docker info --format '{{.MemTotal}}' 2>/dev/null || echo 0)"
  if [ "${MEM_BYTES}" -gt 0 ]; then
    MEM_GB=$(awk -v b="${MEM_BYTES}" 'BEGIN { printf "%.1f", b / 1024 / 1024 / 1024 }')
    MEM_GB_INT=$(awk -v b="${MEM_BYTES}" 'BEGIN { printf "%d", b / 1024 / 1024 / 1024 }')
    if [ "${MEM_GB_INT}" -ge 4 ]; then
      pass "Docker reports ${MEM_GB} GiB available to containers"
    else
      warn "Docker reports only ${MEM_GB} GiB available — this project was validated against a ~3.83 GiB ceiling and runs oracle-free/db-recovery one at a time by design; raise Docker Desktop's memory limit if you hit OOM kills"
    fi
  else
    warn "Could not read Docker's memory limit — check Docker Desktop → Settings → Resources manually"
  fi
else
  warn "Docker not running — cannot check its memory allocation"
fi

# --- Port conflicts -------------------------------------------------------------
echo
echo "Port availability"
ORACLE_FREE_RUNNING=0
if docker ps --format '{{.Names}}' 2>/dev/null | grep -qx "oracle-free"; then
  ORACLE_FREE_RUNNING=1
fi
check_port() {
  local port="$1" label="$2" expected_owner_hint="${3:-}" own_pid_file="${4:-}"
  if command -v lsof >/dev/null 2>&1 && lsof -nP -iTCP:"${port}" -sTCP:LISTEN >/dev/null 2>&1; then
    local owner listen_pid
    listen_pid="$(lsof -nP -iTCP:"${port}" -sTCP:LISTEN -t 2>/dev/null | head -1)"
    owner="$(ps -p "${listen_pid}" -o comm= 2>/dev/null)"
    if [ -n "${own_pid_file}" ] && [ -f "${own_pid_file}" ] && [ "$(cat "${own_pid_file}" 2>/dev/null)" = "${listen_pid}" ]; then
      pass "Port ${port} (${label}) is in use by this project's own 'make start' process (pid ${listen_pid})"
    elif [ -n "${expected_owner_hint}" ] && [[ "${owner}" == *"${expected_owner_hint}"* ]]; then
      pass "Port ${port} (${label}) is in use by '${owner}' — expected, this is the running container"
    else
      warn "Port ${port} (${label}) is already in use${owner:+ by '${owner}'} — stop that process first, or override the port in .env"
    fi
  else
    pass "Port ${port} (${label}) is free"
  fi
}
if [ "${ORACLE_FREE_RUNNING}" -eq 1 ]; then
  check_port 1521 "oracle-free listener" "docker"
else
  check_port 1521 "oracle-free listener"
fi
check_port 1523 "db-recovery listener (on-demand only)"
check_port 8001 "backend API" "" "${REPO_ROOT}/.run/backend.pid"
check_port 3000 "frontend" "" "${REPO_ROOT}/.run/frontend.pid"

# --- Project state -------------------------------------------------------------
echo
echo "Project state"
if [ -f "${REPO_ROOT}/.env" ]; then
  pass ".env present"
else
  warn ".env not found — run: scripts/setup/init_env.sh"
fi
if [ "${ORACLE_FREE_RUNNING}" -eq 1 ]; then
  pass "oracle-free container is running (Mode A: reusing an existing instance)"
elif docker ps -a --format '{{.Names}}' 2>/dev/null | grep -qx "oracle-free"; then
  warn "oracle-free container exists but is stopped — start it with: docker start oracle-free"
else
  warn "No oracle-free container found — either start one yourself (Mode A) or use the standalone profile (Mode B, see docker-compose.standalone.yml / QUICKSTART.md)"
fi

echo
if [ "${FAIL}" -gt 0 ]; then
  echo "${FAIL} blocking issue(s), ${WARN} warning(s). Fix the [fail] items above before continuing."
  exit 1
else
  echo "No blocking issues. ${WARN} warning(s) to review."
  exit 0
fi
