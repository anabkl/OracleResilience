#!/bin/bash
# OracleResilience — functional, failure-mode and security test suite.
#
# Each test states what it proves, runs it against the real environment and
# records PASS/FAIL. Failure-mode tests inject a real fault, check that it is
# detected, retried, recorded and ALERTED, then undo the fault.
#
# Output: evidence/tests/test_report_<timestamp>.md (+ .json)
# Prerequisites: db-primary running, alert receiver running
#   (python3 scripts/alerting/webhook_receiver.py), at least one backup taken.
#
# Usage: tests/run_all_tests.sh
set -Euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT}"
set -a; source .env; set +a
export OR_JOB_CONTEXT=fault_test
C="${ORACLE_CONTAINER_NAME}"
TS="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_DIR="evidence/tests"; mkdir -p "${OUT_DIR}"
LOG="${OUT_DIR}/test_run_${TS}.log"
REPORT="${OUT_DIR}/test_report_${TS}.md"
JSON="${OUT_DIR}/test_report_${TS}.json"
ALERTS="evidence/alerts/alerts.jsonl"
PASS=0; FAIL=0; ROWS=(); JROWS=()

sysdba() { docker exec -i "${C}" sqlplus -s / as sysdba; }
q() {  # q <pdb|-> <sql> : single value
  local pdb="$1" body="$2"
  { echo "SET HEADING OFF FEEDBACK OFF PAGESIZE 0 VERIFY OFF"
    [ "${pdb}" != "-" ] && echo "ALTER SESSION SET CONTAINER = ${pdb};"
    echo "${body}"; echo "EXIT;"; } | sysdba | grep -v '^Session altered' | sed '/^\s*$/d' | tail -1 | tr -d '[:space:]'
}
as_user() {  # as_user <user> <password> <pdb-or-root-service> <sql>
  printf 'CONNECT %s/"%s"@//localhost:1521/%s\nSET HEADING OFF FEEDBACK OFF PAGESIZE 0\n%s\nEXIT;\n' "$1" "$2" "$3" "$4" \
    | docker exec -i "${C}" sqlplus -s /nolog
}
# grep -c prints 0 AND exits 1 when nothing matches: never chain it with "|| echo 0".
failed_alerts() { local n=0; [ -f "${ALERTS}" ] && n=$(grep -c '"status": "FAILED"' "${ALERTS}"); echo "${n:-0}"; }
# Scheduled cron jobs share the job lock: wait for any running one to finish.
idle() { for _ in $(seq 1 120); do [ -d evidence/.locks/backup_job.lockdir ] || return 0; sleep 2; done; }
wait_healthy() { for _ in $(seq 1 60); do docker exec "${C}" healthcheck.sh >/dev/null 2>&1 && return 0; sleep 3; done; return 1; }

record() {  # record <id> <category> <title> <expected> <observed> <0|1>
  local status="PASS"; [ "$6" -ne 0 ] && status="FAIL"
  [ "${status}" = PASS ] && PASS=$((PASS+1)) || FAIL=$((FAIL+1))
  ROWS+=("| $1 | $2 | $3 | $4 | $5 | **${status}** |")
  JROWS+=("$(python3 -c 'import json,sys; print(json.dumps(dict(zip(["id","category","title","expected","observed","status"],sys.argv[1:]))))' "$1" "$2" "$3" "$4" "$5" "${status}")")
  printf '%-4s %-5s %s -> %s\n' "$1" "${status}" "$3" "$5" | tee -a "${LOG}"
}

echo "OracleResilience test run ${TS}" | tee "${LOG}"
docker exec "${C}" healthcheck.sh >/dev/null 2>&1 || { echo "starting ${C}..."; docker compose up -d db-primary >/dev/null 2>&1; wait_healthy; }
curl -s -o /dev/null -X POST -d '{}' "${NOTIFY_WEBHOOK_URL}" 2>/dev/null \
  || echo "WARNING: alert receiver not reachable at ${NOTIFY_WEBHOOK_URL}; alert checks will fail" | tee -a "${LOG}"

# ---------------------------------------------------------------- functional
mode=$(q - "SELECT log_mode FROM v\$database;")
record T01 Functional "Database runs in ARCHIVELOG mode" "ARCHIVELOG" "${mode}" "$([ "${mode}" = ARCHIVELOG ]; echo $?)"

fra=$(q - "SELECT value FROM v\$parameter WHERE name='db_recovery_file_dest';")
record T02 Functional "Fast Recovery Area configured" "${FRA_PATH}" "${fra}" "$([ "${fra}" = "${FRA_PATH}" ]; echo $?)"

cfg=$(printf 'SHOW RETENTION POLICY;\nSHOW CONTROLFILE AUTOBACKUP;\n' > rman/validation/.t_show.rman; scripts/backup/run_rman.sh rman/validation/.t_show.rman 2>&1; rm -f rman/validation/.t_show.rman)
ok=1; echo "${cfg}" | grep -q "RECOVERY WINDOW OF ${RECOVERY_WINDOW_DAYS} DAYS" && echo "${cfg}" | grep -q "CONTROLFILE AUTOBACKUP ON" && ok=0
record T03 Functional "RMAN retention policy + controlfile autobackup" "window ${RECOVERY_WINDOW_DAYS} days, autobackup ON" "$([ $ok = 0 ] && echo as expected || echo missing)" "${ok}"

idle
t0=$(date +%s); scripts/backup/run_backup_job.sh level1_differential >>"${LOG}" 2>&1; rc=$?; dt=$(( $(date +%s) - t0 ))
record T04 Functional "Level 1 differential incremental backup job" "exit 0, copy synced" "exit ${rc} in ${dt}s" "${rc}"

t0=$(date +%s); scripts/backup/run_rman.sh rman/validation/validate_restore.rman >>"${LOG}" 2>&1; rc=$?; dt=$(( $(date +%s) - t0 ))
record T05 Functional "RESTORE DATABASE VALIDATE CHECK LOGICAL (restorability)" "no corrupt block, exit 0" "exit ${rc} in ${dt}s" "${rc}"

# ---------------------------------------------------------------- failure modes
idle
a0=$(failed_alerts)
OR_FAULT_BACKUP_PATH=/nonexistent/destination BACKUP_MAX_RETRIES=1 BACKUP_RETRY_DELAY_SECONDS=2 \
  scripts/backup/run_backup_job.sh archivelog >>"${LOG}" 2>&1; rc=$?
last=$(tail -1 evidence/metrics/job_history.jsonl | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["overall_status"], "attempts="+str(d["attempts"]))')
sleep 1; a1=$(failed_alerts)
ok=1; [ "${rc}" -eq 1 ] && [ "${a1}" -gt "${a0}" ] && ok=0
record T06 Failure "Invalid backup destination: retried, recorded, alerted" "exit 1, 2 attempts, FAILED alert" "exit ${rc}, ${last}, alerts +$((a1-a0))" "${ok}"

idle
a0=$(failed_alerts)
docker stop "${C}" >/dev/null
scripts/backup/run_backup_job.sh archivelog >>"${LOG}" 2>&1; rc=$?
sleep 1; a1=$(failed_alerts)
docker start "${C}" >/dev/null; wait_healthy
ok=1; [ "${rc}" -ne 0 ] && [ "${a1}" -gt "${a0}" ] && ok=0
record T07 Failure "Database down: preflight refuses the job and alerts" "non-zero exit, FAILED alert" "exit ${rc}, alerts +$((a1-a0))" "${ok}"

piece=$(ls backups/secondary/FREE_ARC_*.bkp | tail -1)
cp -p "${piece}" "/tmp/or_piece_backup.bkp"
chmod u+w "${piece}"; printf 'CORRUPTED' | dd of="${piece}" bs=1 seek=4096 conv=notrunc status=none
a0=$(failed_alerts)
scripts/backup/verify_secondary.sh >>"${LOG}" 2>&1; rc=$?
sleep 1; a1=$(failed_alerts)
cp -p "/tmp/or_piece_backup.bkp" "${piece}"; chmod 444 "${piece}"; rm -f /tmp/or_piece_backup.bkp
scripts/backup/verify_secondary.sh >>"${LOG}" 2>&1; rc2=$?
ok=1; [ "${rc}" -ne 0 ] && [ "${a1}" -gt "${a0}" ] && [ "${rc2}" -eq 0 ] && ok=0
record T08 Failure "Silent corruption of the separate copy (bit rot)" "detected by SHA-256 audit, FAILED alert" "audit exit ${rc}, alerts +$((a1-a0)), after repair exit ${rc2}" "${ok}"

idle
( scripts/backup/run_backup_job.sh archivelog >>"${LOG}" 2>&1 ) & bg=$!
sleep 3
out=$(scripts/backup/run_backup_job.sh archivelog 2>&1); rc=$?
wait "${bg}"
ok=1; [ "${rc}" -ne 0 ] && echo "${out}" | grep -q "already running" && ok=0
record T09 Failure "Two jobs at once: second refused by the lock" "refused, no overlap" "exit ${rc}$(echo "${out}" | grep -q 'already running' && echo ', already running')" "${ok}"

# ---------------------------------------------------------------- security
out=$(as_user "${BACKUP_OPERATOR_USER}" "${BACKUP_OPERATOR_PASSWORD}" "${ORACLE_PDB_NAME}" "SELECT COUNT(*) FROM ${APP_SCHEMA_USER}.clients;")
ok=1; echo "${out}" | grep -qE "ORA-00942|ORA-01031" && ok=0
record T10 Security "Backup operator cannot read business data" "ORA-00942/01031" "$(echo "${out}" | grep -oE 'ORA-[0-9]+' | head -1)" "${ok}"

priv=$(q - "SELECT sysdba||'/'||sysbackup FROM v\$pwfile_users WHERE username = UPPER('${BACKUP_OPERATOR_USER}');")
record T11 Security "Backup operator holds SYSBACKUP only (not SYSDBA)" "FALSE/TRUE" "${priv}" "$([ "${priv}" = "FALSE/TRUE" ]; echo $?)"

out=$(as_user "${RESILIENCE_MONITOR_USER}" "${RESILIENCE_MONITOR_PASSWORD}" "${ORACLE_PDB_NAME}" "DELETE FROM ${APP_SCHEMA_USER}.clients WHERE ROWNUM = 1;")
ok=1; echo "${out}" | grep -qE "ORA-00942|ORA-01031|ORA-41900" && ok=0
record T12 Security "Monitoring account is read-only" "write refused" "$(echo "${out}" | grep -oE 'ORA-[0-9]+' | head -1)" "${ok}"

dba=$(q "${ORACLE_PDB_NAME}" "SELECT COUNT(*) FROM dba_role_privs WHERE grantee = UPPER('${APP_SCHEMA_USER}') AND granted_role IN ('DBA','IMP_FULL_DATABASE','EXP_FULL_DATABASE');")
any=$(q "${ORACLE_PDB_NAME}" "SELECT COUNT(*) FROM dba_sys_privs WHERE grantee = UPPER('${APP_SCHEMA_USER}') AND privilege LIKE '% ANY %';")
unl=$(q "${ORACLE_PDB_NAME}" "SELECT COUNT(*) FROM dba_sys_privs WHERE grantee = UPPER('${APP_SCHEMA_USER}') AND privilege = 'UNLIMITED TABLESPACE';")
record T13 Security "App schema owner: no DBA role, no ANY privilege, no unlimited tablespace" "0 / 0 / 0" "${dba} / ${any} / ${unl}" "$([ "${dba}" = 0 ] && [ "${any}" = 0 ] && [ "${unl}" = 0 ]; echo $?)"

leaks=0
while IFS='=' read -r k v; do
  [[ "${k}" == *_PASSWORD || "${k}" == API_SECRET_KEY ]] || continue
  [ -n "${v}" ] && git grep -qF -- "${v}" -- . 2>/dev/null && leaks=$((leaks+1))
done < .env
tracked=$(git ls-files .env | wc -l)
record T14 Security "No secret in Git (values of .env searched in all tracked files)" "0 leaks, .env untracked" "${leaks} leaks, .env tracked=${tracked}" "$([ "${leaks}" = 0 ] && [ "${tracked}" = 0 ]; echo $?)"

perm=$(stat -c '%a' "$(ls backups/secondary/*.bkp | head -1)")
record T15 Security "Separate copy pieces are read-only" "444" "${perm}" "$([ "${perm}" = 444 ]; echo $?)"

# ---------------------------------------------------------------- report
TOTAL=$((PASS+FAIL))
{
  echo "# Test report — ${TS}"
  echo
  echo "Environment: $(docker exec "${C}" bash -c 'echo "select banner_full from v\$version;" | sqlplus -s / as sysdba' | grep -m1 Oracle | sed 's/ - Develop.*//'), container ${C}"
  echo
  echo "**Result: ${PASS}/${TOTAL} passed** ($(( PASS * 100 / TOTAL ))% success rate)"
  echo
  echo "| ID | Category | Test | Expected | Observed | Status |"
  echo "|---|---|---|---|---|---|"
  printf '%s\n' "${ROWS[@]}"
  echo
  echo "Full log: \`${LOG}\`"
} > "${REPORT}"
printf '[%s]\n' "$(IFS=,; echo "${JROWS[*]}")" > "${JSON}"
echo
echo "RESULT: ${PASS}/${TOTAL} passed -> ${REPORT}"
[ "${FAIL}" -eq 0 ]
