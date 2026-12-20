#!/usr/bin/env bash
# OracleResilience — end-to-end, idempotent setup ("make setup").
#
# Mode A only (reusing an existing oracle-free container, per ADR-0003).
# For a from-scratch install with no pre-existing Oracle instance, see
# scripts/setup/setup_standalone.sh (Mode B) instead — never run both
# against the same machine at the same time (CLAUDE.md / the Mode-B
# compose profile is isolated but Oracle itself is memory-heavy; this
# project is validated running one Oracle instance at a time).
#
# Every step here is individually idempotent (checked directly — see each
# script's own comments) so this is safe to re-run after a partial
# failure, a `git pull`, or just to confirm everything is still in the
# expected state.
#
# Usage: scripts/setup/setup.sh
set -Eeuo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
# shellcheck source=../lib/common.sh
source "${REPO_ROOT}/scripts/lib/common.sh"

step() { echo; echo "=== $* ==="; }

step "1/8 — environment prerequisites (make doctor)"
if ! "${SCRIPT_DIR}/doctor.sh"; then
  echo "[setup] doctor.sh found a blocking issue — fix it and re-run scripts/setup/setup.sh." >&2
  exit 1
fi

step "2/8 — .env"
"${SCRIPT_DIR}/init_env.sh"

load_env
CONTAINER="${ORACLE_CONTAINER_NAME:-oracle-free}"

step "3/8 — oracle-free availability"
if ! docker ps --format '{{.Names}}' | grep -qx "${CONTAINER}"; then
  if docker ps -a --format '{{.Names}}' | grep -qx "${CONTAINER}"; then
    echo "[setup] '${CONTAINER}' exists but is stopped — starting it (non-destructive)..."
    RESTART_AT="$(date -u +%Y-%m-%dT%H:%M:%S)"
    docker start "${CONTAINER}"
    echo "[setup] Waiting for the database to open..."
    # A bare "sqlplus connects" check is not sufficient: the listener can
    # accept a connection and still hit ORA-01034 before the instance is
    # actually up. gvenzl/oracle-free prints this exact line, on every
    # start (verified: a restart, not just first boot), once truly ready —
    # scoped to --since this restart so a stale line from a previous boot
    # can't produce a false-positive match.
    for _ in $(seq 1 60); do
      if docker logs --since "${RESTART_AT}" "${CONTAINER}" 2>&1 | grep -q "DATABASE IS READY TO USE"; then
        break
      fi
      sleep 2
    done
  else
    echo "[setup] No '${CONTAINER}' container found." >&2
    echo "[setup] This is Mode A setup (reuse an existing Oracle instance)." >&2
    echo "[setup] Either start your own Oracle container named '${CONTAINER}' first, or" >&2
    echo "[setup] use scripts/setup/setup_standalone.sh for a from-scratch install (Mode B)." >&2
    exit 1
  fi
fi

step "4/8 — least-privilege database accounts"
docker exec -i -e BACKUP_OPERATOR_USER -e BACKUP_OPERATOR_PASSWORD \
  "${CONTAINER}" bash < "${REPO_ROOT}/scripts/db/setup/01_create_backup_operator.sh"
docker exec -i -e RESILIENCE_MONITOR_USER -e RESILIENCE_MONITOR_PASSWORD \
  "${CONTAINER}" bash < "${REPO_ROOT}/scripts/db/setup/02_create_monitor_user.sh"

step "5/8 — ARCHIVELOG mode + Fast Recovery Area"
docker exec -i -e FRA_SIZE_GB -e FRA_PATH \
  "${CONTAINER}" bash < "${REPO_ROOT}/scripts/db/setup/03_enable_archivelog_and_fra.sh"

step "6/8 — application schema + RMAN persistent configuration + synthetic dataset"
"${REPO_ROOT}/scripts/db/apply_schema.sh"
"${REPO_ROOT}/scripts/backup/run_rman.sh" rman/config/00_configure_environment.rman \
  "${RECOVERY_WINDOW_DAYS:-7}" "${BACKUP_PRIMARY_PATH}"
"${REPO_ROOT}/scripts/data/generate_synthetic_data.sh"

step "7/8 — Python environments"
for venv_dir in "${REPO_ROOT}" "${REPO_ROOT}/backend"; do
  if [ ! -d "${venv_dir}/.venv" ]; then
    echo "[setup] Creating venv in ${venv_dir}..."
    python3 -m venv "${venv_dir}/.venv"
  fi
  echo "[setup] Installing ${venv_dir}/requirements.txt..."
  "${venv_dir}/.venv/bin/pip" install --quiet --upgrade pip
  "${venv_dir}/.venv/bin/pip" install --quiet -r "${venv_dir}/requirements.txt"
done

step "8/8 — frontend dependencies"
( cd "${REPO_ROOT}/frontend" && npm install )

echo
echo "[setup] Done. Next: make start"
