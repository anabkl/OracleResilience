#!/bin/bash
# OracleResilience — one-command environment bootstrap.
#
# Builds the complete, production-like environment from nothing:
#   1. .env with strong random passwords (only if .env does not exist yet)
#   2. Python virtualenv for the data generator / measurement tools
#   3. db-primary container (Oracle Database Free 23ai) started and healthy
#   4. ARCHIVELOG mode + Fast Recovery Area
#   5. Least-privilege accounts: C##BACKUP_OPERATOR (SYSBACKUP only),
#      C##RESILIENCE_MONITOR (read-only catalog), insurance_app (schema owner)
#   6. Insurance schema (clients, policies, claims, payments, audit trail)
#   7. Realistic dataset: public insurance profiles scaled to 50,000 clients
#      and ~1.2 M payments (names and IDs stay fictional)
#   8. RMAN persistent configuration (retention, autobackup, deletion policy)
#   9. First Level 0 backup through the real automation pipeline
#
# Every step is idempotent: re-running bootstrap.sh on an existing
# environment changes nothing that is already in place.
#
# Usage: [ORACLE_HOST_PORT=1522] scripts/bootstrap.sh [--skip-backup]
set -Eeuo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${ROOT}"

SKIP_BACKUP=0
[ "${1:-}" = "--skip-backup" ] && SKIP_BACKUP=1

step() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
ok()   { printf '\033[0;32m    OK\033[0m %s\n' "$*"; }
fail() { printf '\033[0;31m    FAIL\033[0m %s\n' "$*" >&2; exit 1; }

# --- 0. prerequisites -----------------------------------------------------
step "Checking prerequisites"
command -v docker  >/dev/null || fail "docker not found (install Docker Desktop / Docker Engine)"
docker info >/dev/null 2>&1   || fail "Docker daemon not reachable (is Docker Desktop running?)"
docker compose version >/dev/null 2>&1 || fail "docker compose v2 plugin not found"
command -v python3 >/dev/null || fail "python3 not found"
ok "docker $(docker version --format '{{.Server.Version}}'), $(python3 --version)"

# --- 1. .env ----------------------------------------------------------------
step "Preparing .env (secrets never committed)"
if [ ! -f .env ]; then
  python3 - <<'PY'
import os, re, secrets, string
alphabet = string.ascii_letters + string.digits
def pwd():  # Oracle-safe: starts with a letter, no quoting issues
    return "Or" + "".join(secrets.choice(alphabet) for _ in range(18)) + "_9"
src = open(".env.example").read()
out = []
for line in src.splitlines():
    if line.startswith("API_SECRET_KEY="):
        line = "API_SECRET_KEY=" + secrets.token_hex(32)
    elif line.startswith("ORACLE_HOST_PORT=") and os.environ.get("ORACLE_HOST_PORT"):
        line = "ORACLE_HOST_PORT=" + os.environ["ORACLE_HOST_PORT"]  # e.g. 1522 when a local Oracle already uses 1521
    elif "changeme_" in line:
        key = line.split("=", 1)[0]
        line = f"{key}={pwd()}"
    out.append(line)
open(".env", "w").write("\n".join(out) + "\n")
PY
  chmod 600 .env
  ok "generated .env with random passwords (chmod 600)"
else
  ok ".env already exists — kept as is"
fi
set -a; source .env; set +a
CONTAINER="${ORACLE_CONTAINER_NAME}"

# --- 2. python venv ---------------------------------------------------------
step "Python virtualenv"
if [ ! -x .venv/bin/python3 ]; then
  python3 -m venv .venv || fail "python3 -m venv failed (on Ubuntu: sudo apt install -y python3-venv)"
fi
.venv/bin/pip install -q --upgrade pip >/dev/null
.venv/bin/pip install -q -r requirements.txt
ok "$(.venv/bin/python3 -c 'import oracledb; print("python-oracledb", oracledb.__version__)')"

# --- 3. primary container -----------------------------------------------------
step "Starting db-primary (Oracle Database Free)"
mkdir -p backups/secondary evidence/logs evidence/metrics
docker compose up -d db-primary
printf '    waiting for the database to be healthy'
for _ in $(seq 1 90); do
  if docker exec "${CONTAINER}" healthcheck.sh >/dev/null 2>&1; then echo; break; fi
  printf '.'; sleep 5
done
docker exec "${CONTAINER}" healthcheck.sh >/dev/null 2>&1 || fail "db-primary did not become healthy (docker logs ${CONTAINER})"
ok "$(docker exec "${CONTAINER}" bash -c 'echo "select banner_full from v\$version;" | sqlplus -s / as sysdba' | grep -m1 Oracle)"

# Volumes are created root-owned; the oracle OS user must own them.
docker exec -u 0 "${CONTAINER}" bash -c "mkdir -p '${BACKUP_PRIMARY_PATH}' '${FRA_PATH}' && chown -R oracle:oinstall '${BACKUP_PRIMARY_PATH}' '${FRA_PATH}'"
ok "primary backup storage ${BACKUP_PRIMARY_PATH} and FRA ${FRA_PATH} owned by oracle"

# --- 4. ARCHIVELOG + FRA ----------------------------------------------------
step "ARCHIVELOG mode + Fast Recovery Area"
docker exec -i -e FRA_PATH -e FRA_SIZE_GB "${CONTAINER}" bash < scripts/db/setup/03_enable_archivelog_and_fra.sh

# --- 5. least-privilege accounts --------------------------------------------
step "Least-privilege accounts"
user_exists() {
  docker exec -i "${CONTAINER}" sqlplus -s / as sysdba <<EOF | tr -d '[:space:]'
SET HEADING OFF FEEDBACK OFF PAGESIZE 0
SELECT COUNT(*) FROM cdb_users WHERE username = UPPER('$1') AND con_id = 1;
EXIT;
EOF
}
if [ "$(user_exists "${BACKUP_OPERATOR_USER}")" = "0" ]; then
  docker exec -i -e BACKUP_OPERATOR_USER -e BACKUP_OPERATOR_PASSWORD "${CONTAINER}" bash < scripts/db/setup/01_create_backup_operator.sh
else ok "${BACKUP_OPERATOR_USER} already exists"; fi
if [ "$(user_exists "${RESILIENCE_MONITOR_USER}")" = "0" ]; then
  docker exec -i -e RESILIENCE_MONITOR_USER -e RESILIENCE_MONITOR_PASSWORD "${CONTAINER}" bash < scripts/db/setup/02_create_monitor_user.sh
else ok "${RESILIENCE_MONITOR_USER} already exists"; fi

# --- 6. schema ----------------------------------------------------------------
step "Insurance schema"
scripts/db/apply_schema.sh
docker exec -i "${CONTAINER}" sqlplus -s / as sysdba "@/dev/stdin" "${ORACLE_PDB_NAME}" "${APP_SCHEMA_USER}" \
  < database/users/03_grant_flashback_scn.sql >/dev/null
ok "schema + DBMS_FLASHBACK grant in place"

# --- 7. data ------------------------------------------------------------------
step "Synthetic dataset (fictional data only)"
scripts/data/generate_synthetic_data.sh

# --- 8. RMAN configuration ----------------------------------------------------
step "RMAN persistent configuration"
scripts/backup/run_rman.sh rman/config/00_configure_environment.rman "${RECOVERY_WINDOW_DAYS}" "${BACKUP_PRIMARY_PATH}" \
  > evidence/logs/rman_configure.log 2>&1 || { tail -30 evidence/logs/rman_configure.log; fail "RMAN configuration failed"; }
grep -E "RETENTION POLICY|CONTROLFILE AUTOBACKUP ON|ARCHIVELOG DELETION" evidence/logs/rman_configure.log | sed 's/^/    /'
ok "full output: evidence/logs/rman_configure.log"

# --- 9. first backup ----------------------------------------------------------
if [ "${SKIP_BACKUP}" -eq 0 ]; then
  step "First Level 0 backup (through the automation pipeline)"
  scripts/backup/run_backup_job.sh level0
fi

step "Environment ready"
cat <<EOF
    Primary DB     : ${CONTAINER} (localhost:${ORACLE_HOST_PORT}/${ORACLE_PDB_NAME})
    Primary backups: ${CONTAINER}:${BACKUP_PRIMARY_PATH}
    Separate copy  : ${ROOT}/backups/secondary
    Next steps     : scripts/install_cron.sh      (automated schedule)
                     scripts/dr/run_scenario.sh all  (DR Lab A/B/C + RPO/RTO)
EOF
