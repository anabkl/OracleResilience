#!/usr/bin/env bash
# OracleResilience — Mode B: a complete, from-scratch primary database for
# anyone who does NOT already have an `oracle-free` container (Mode A
# reuses an existing one instead — see scripts/setup/setup.sh).
#
# Isolated by design: its own container name (oracleresilience-db-standalone),
# network (oracleresilience-standalone-net), named volume
# (oracleresilience_db_standalone_data), and host port (1525 by default) —
# nothing here can collide with oracle-free or db-recovery.
#
# Safety: refuses to start if oracle-free is already running, so this
# project never runs two Oracle instances at once on a resource-constrained
# machine (see docs/architecture/environment.md's ~3.83 GiB Docker VM
# ceiling). If you need both, stop oracle-free first: `make db-stop`.
#
# Usage: scripts/setup/setup_standalone.sh
set -Eeuo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_ROOT}"
# shellcheck source=../lib/common.sh
source "${REPO_ROOT}/scripts/lib/common.sh"

STANDALONE_CONTAINER="oracleresilience-db-standalone"
STANDALONE_PORT="${ORACLE_STANDALONE_HOST_PORT:-1525}"

echo "=== Mode B: standalone Oracle setup (${STANDALONE_CONTAINER}) ==="
echo

if docker ps --format '{{.Names}}' 2>/dev/null | grep -qx "oracle-free"; then
  echo "[setup-standalone] REFUSING to start: 'oracle-free' is currently running." >&2
  echo "[setup-standalone] Running two Oracle instances at once risks OOM on a" >&2
  echo "[setup-standalone] resource-constrained machine (see docs/architecture/environment.md)." >&2
  echo "[setup-standalone] Stop it first if you really want both: make db-stop" >&2
  exit 1
fi

load_env 2>/dev/null || true

if [ -z "${ORACLE_STANDALONE_SYS_PASSWORD:-}" ]; then
  echo "[setup-standalone] ORACLE_STANDALONE_SYS_PASSWORD not set in .env — generating one now."
  GENERATED_PW="$(openssl rand -hex 24)"
  {
    echo ""
    echo "# Mode B (standalone) — added by setup_standalone.sh"
    echo "ORACLE_STANDALONE_SYS_PASSWORD=${GENERATED_PW}"
    echo "ORACLE_STANDALONE_HOST_PORT=${STANDALONE_PORT}"
  } >> "${REPO_ROOT}/.env"
  chmod 600 "${REPO_ROOT}/.env"
  export ORACLE_STANDALONE_SYS_PASSWORD="${GENERATED_PW}"
  echo "[setup-standalone] Generated and stored in .env (not printed here)."
fi

echo
echo "=== 1/6 — starting ${STANDALONE_CONTAINER} ==="
docker compose --profile standalone up -d db-standalone

echo
echo "=== 2/6 — waiting for the database to open (this can take 2-3 minutes on first boot) ==="
# gvenzl/oracle-free prints this exact line once the instance + PDB are
# genuinely open — a bare "sqlplus connects" check is NOT sufficient: the
# listener can accept a connection and still hit ORA-01034 because the
# instance itself isn't up yet (hit for real while building this script).
READY=0
for i in $(seq 1 90); do
  if docker logs "${STANDALONE_CONTAINER}" 2>&1 | grep -q "DATABASE IS READY TO USE"; then
    READY=1
    echo "[setup-standalone] Database ready after ~$((i * 2))s."
    break
  fi
  sleep 2
done
if [ "${READY}" -ne 1 ]; then
  echo "[setup-standalone] Database never became ready — check: docker logs ${STANDALONE_CONTAINER}" >&2
  exit 1
fi

echo
echo "=== 3/6 — least-privilege database accounts ==="
ORACLE_CONTAINER_NAME="${STANDALONE_CONTAINER}" docker exec -i -e BACKUP_OPERATOR_USER -e BACKUP_OPERATOR_PASSWORD \
  "${STANDALONE_CONTAINER}" bash < "${REPO_ROOT}/scripts/db/setup/01_create_backup_operator.sh"
ORACLE_CONTAINER_NAME="${STANDALONE_CONTAINER}" docker exec -i -e RESILIENCE_MONITOR_USER -e RESILIENCE_MONITOR_PASSWORD \
  "${STANDALONE_CONTAINER}" bash < "${REPO_ROOT}/scripts/db/setup/02_create_monitor_user.sh"

echo
echo "=== 4/6 — ARCHIVELOG mode + Fast Recovery Area ==="
docker exec -i -e FRA_SIZE_GB -e FRA_PATH \
  "${STANDALONE_CONTAINER}" bash < "${REPO_ROOT}/scripts/db/setup/03_enable_archivelog_and_fra.sh"

echo
echo "=== 5/6 — application schema + RMAN config + synthetic dataset ==="
export ORACLE_CONTAINER_NAME="${STANDALONE_CONTAINER}"
export ORACLE_HOST_PORT="${STANDALONE_PORT}"
"${REPO_ROOT}/scripts/db/apply_schema.sh"
"${REPO_ROOT}/scripts/backup/run_rman.sh" \
  rman/config/00_configure_environment.rman "${RECOVERY_WINDOW_DAYS:-7}" "${BACKUP_PRIMARY_PATH}"
"${REPO_ROOT}/scripts/data/generate_synthetic_data.sh"

echo
echo "=== 6/6 — done ==="
echo "[setup-standalone] ${STANDALONE_CONTAINER} is ready on host port ${STANDALONE_PORT}."
echo "[setup-standalone] To point the dashboard at it instead of oracle-free, set in .env:"
echo "    ORACLE_CONTAINER_NAME=${STANDALONE_CONTAINER}"
echo "    ORACLE_HOST_PORT=${STANDALONE_PORT}"
echo "[setup-standalone] Then: make start"
echo "[setup-standalone] To tear down (data volume is preserved unless you add -v yourself):"
echo "    docker compose --profile standalone down"
