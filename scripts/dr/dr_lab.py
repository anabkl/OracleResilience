#!/usr/bin/env python3
"""OracleResilience — automated Disaster Recovery Lab with measured MTTD, RTO and RPO.

Three incidents, each mapped to a real cause of data loss for the insurer
(see docs/architecture/risk-assessment.md):

  B  media failure    the claims/payments datafile is lost while the business
                      keeps working. Detected by a health probe, repaired online
                      with RESTORE/RECOVER DATAFILE. The rest of the database
                      stays open. Expected RPO = 0 (complete recovery).

  C  human error      an operator deletes every claim settlement payment and
                      commits. Repaired with a PDB point-in-time recovery to the
                      SCN just before the mistake. The CDB (and any other PDB)
                      stays open. Expected: deleted rows back, data loss limited
                      to the work done after the chosen SCN (counted).

  A  site disaster    the primary server is lost (container killed, never
                      restarted). The whole database is rebuilt on a separate
                      recovery server (db-recovery) using ONLY the separate,
                      SHA-256 verified backup copy. Expected RPO <= archivelog
                      backup interval: measured exactly with the ledger.

While each scenario runs, scripts/workload/transaction_stream.py commits a
business transaction every 2 s and records every acknowledged commit in a
ledger outside the database. RPO is computed from that ledger, not estimated:
    lost_txns    = acknowledged commits missing after recovery
    rpo_seconds  = incident time - commit time of the last surviving commit

Timeline measured for every scenario (UTC, ms precision):
    t_incident -> t_detected            = MTTD
    t_detected -> t_service_restored    = RTO (end to end, what the business feels)
    RMAN restore+recover elapsed        = RMAN time (from the RMAN step alone)

Everything is written to evidence/dr-lab/<run_id>/ (step logs with passwords
masked, result.json) and appended to evidence/metrics/dr_results.jsonl.

Usage (via scripts/dr/run_scenario.sh, which loads .env):
  scripts/dr/run_scenario.sh B|C|A|all
"""
import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ENV = os.environ
PRIMARY = ENV.get("ORACLE_CONTAINER_NAME", "oracleresilience-db-primary")
RECOVERY = "oracleresilience-db-recovery"
PDB = ENV.get("ORACLE_PDB_NAME", "FREEPDB1")
APP = ENV.get("APP_SCHEMA_USER", "insurance_app")
SECRETS = [v for k, v in ENV.items() if k.endswith("_PASSWORD") and v]
RTO_TARGET_S = int(ENV.get("RTO_TARGET_MINUTES", "60")) * 60
RPO_TARGET_S = int(ENV.get("RPO_TARGET_MINUTES", "15")) * 60
PY = os.path.join(ROOT, ".venv", "bin", "python3")


# --------------------------------------------------------------------------- utils
def now() -> float:
    return time.time()


def iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="milliseconds")


def mask(text: str) -> str:
    for s in SECRETS:
        text = text.replace(s, "********")
    return text


def notify(status: str, scenario: str, message: str, result: dict = None):
    """Best-effort live notification of the incident lifecycle (INCIDENT -> RECOVERING -> RECOVERED)
    to NOTIFY_WEBHOOK_URL; the alert receiver logs it and forwards it to WhatsApp when configured.
    Never raises: a notification problem must not disturb a recovery."""
    url = ENV.get("NOTIFY_WEBHOOK_URL")
    if not url:
        return
    body = {"project": "OracleResilience", "status": status, "job_type": f"dr_{scenario}", "scenario": scenario, "message": mask(message)}
    if result is not None:
        body["result"] = json.loads(mask(json.dumps(result)))
    try:
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req, timeout=5).close()
    except Exception:
        pass


class Run:
    def __init__(self, scenario: str):
        self.scenario = scenario
        self.run_id = f"{scenario}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
        self.dir = os.path.join(ROOT, "evidence", "dr-lab", self.run_id)
        os.makedirs(self.dir, exist_ok=True)
        self.step_no = 0
        self.events = []
        self.incident = ""
        self.announce_recovery = False
        # live.jsonl: one event per line, read by the Incident Room console while the drill runs
        self.live = os.path.join(self.dir, "live.jsonl")
        self._live({"event": "start", "scenario": scenario, "run_id": self.run_id})

    def _live(self, rec: dict):
        try:
            with open(self.live, "a") as f:
                f.write(json.dumps({"t": iso(now()), **rec}) + "\n")
        except OSError:
            pass

    def log(self, msg: str):
        line = f"{iso(now())}  {msg}"
        print(f"\033[1;36m[{self.scenario}]\033[0m {line}", flush=True)
        self.events.append(line)
        self._live({"event": "log", "msg": mask(msg)})
        # incident lifecycle for the on-call channel
        if msg.startswith("INCIDENT"):
            self.incident = msg
        elif msg.startswith("DETECTED"):
            notify("INCIDENT", self.scenario, f"{self.incident}\n{msg}")
            self.announce_recovery = True
        elif self.announce_recovery:
            notify("RECOVERING", self.scenario, msg)
            self.announce_recovery = False

    def save(self, name: str, text: str):
        self.step_no += 1
        path = os.path.join(self.dir, f"{self.step_no:02d}_{name}.log")
        with open(path, "w") as f:
            f.write(mask(text))
        return path


def sh(args, stdin: str = None, check: bool = False) -> subprocess.CompletedProcess:
    p = subprocess.run(args, input=stdin, capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError(mask(f"command failed ({p.returncode}): {' '.join(args)}\n{p.stdout}\n{p.stderr}"))
    return p


def sql(container: str, body: str, pdb: str = None) -> str:
    head = "SET HEADING OFF FEEDBACK OFF PAGESIZE 0 LINESIZE 300 VERIFY OFF TRIMSPOOL ON\n"
    if pdb:
        head += f"ALTER SESSION SET CONTAINER = {pdb};\n"
    p = sh(["docker", "exec", "-i", container, "sqlplus", "-s", "/", "as", "sysdba"], head + body + "\nEXIT;\n")
    return p.stdout


def sql_value(container: str, query: str, pdb: str = None) -> str:
    out = sql(container, query, pdb)
    vals = [ln.strip() for ln in out.splitlines() if ln.strip() and not ln.startswith("Session")]
    return vals[-1] if vals else ""


def rman(run: Run, name: str, container: str, script: str, sysbackup: bool) -> tuple:
    """Runs an RMAN script; credentials go on stdin only. Returns (rc, output, seconds)."""
    if sysbackup:
        connect = f'connect target "{ENV["BACKUP_OPERATOR_USER"]}/{ENV["BACKUP_OPERATOR_PASSWORD"]} AS SYSBACKUP"\n'
    else:
        connect = "connect target /\n"
    t0 = now()
    p = sh(["docker", "exec", "-i", container, "rman"], connect + script + "\nexit\n")
    dt = now() - t0
    out = p.stdout + p.stderr
    run.save(f"rman_{name}", f"-- RMAN script --\n{script}\n-- output ({dt:.1f}s, rc={p.returncode}) --\n{out}")
    return p.returncode, out, dt


def wait_healthy(container: str, timeout: int = 600) -> float:
    t0 = now()
    while now() - t0 < timeout:
        if sh(["docker", "exec", container, "healthcheck.sh"]).returncode == 0:
            return now() - t0
        time.sleep(3)
    raise RuntimeError(f"{container} not healthy after {timeout}s")


def run_backup_job(job: str) -> int:
    return subprocess.run([os.path.join(ROOT, "scripts/backup/run_backup_job.sh"), job],
                          env={**ENV, "OR_JOB_CONTEXT": "drill"},
                          stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT).returncode


# --------------------------------------------------------------------------- workload / ledger
class Stream:
    def __init__(self, run: Run, interval: float = 2.0):
        self.run = run
        self.ledger = os.path.join(run.dir, f"ledger_{run.run_id}.jsonl")
        self.proc = subprocess.Popen(
            [PY, os.path.join(ROOT, "scripts/workload/transaction_stream.py"),
             "--run-id", run.run_id, "--interval", str(interval), "--ledger-dir", run.dir],
            stdout=open(os.path.join(run.dir, "workload_stream.log"), "w"), stderr=subprocess.STDOUT)

    def entries(self) -> list:
        if not os.path.exists(self.ledger):
            return []
        with open(self.ledger) as f:
            return [json.loads(x) for x in f if x.strip()]

    def wait_for(self, n: int, timeout: int = 60):
        t0 = now()
        while len(self.entries()) < n and now() - t0 < timeout:
            time.sleep(0.5)
        if len(self.entries()) < n:
            raise RuntimeError(f"workload stream did not reach {n} commits, see {self.run.dir}/workload_stream.log")

    def stop(self):
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGTERM)
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def ledger_rpo(stream: Stream, container: str, t_incident: float) -> dict:
    """Compares the ledger (truth) with what survived in the recovered database."""
    entries = stream.entries()
    acked_before = [e for e in entries if e["committed_at"] and
                    datetime.fromisoformat(e["committed_at"]).timestamp() <= t_incident]
    last = sql_value(container, f"SELECT NVL(MAX(TO_NUMBER(SUBSTR(transaction_uid, -6))), 0) FROM {APP}.transaction_audit "
                                f"WHERE transaction_uid LIKE 'STREAM-{stream.run.run_id}-%';", PDB)
    last_seq = int(last) if last.isdigit() else 0
    lost = [e for e in acked_before if e["seq"] > last_seq]
    survived = [e for e in acked_before if e["seq"] <= last_seq]
    if not lost:
        rpo = 0.0
    elif survived:
        rpo = t_incident - datetime.fromisoformat(survived[-1]["committed_at"]).timestamp()
    else:
        rpo = t_incident - datetime.fromisoformat(acked_before[0]["committed_at"]).timestamp()
    return {"acked_commits_before_incident": len(acked_before), "last_recovered_seq": last_seq,
            "lost_commits": len(lost), "rpo_seconds": round(rpo, 1),
            "first_lost_uid": lost[0]["uid"] if lost else None}


def counts(container: str) -> dict:
    out = sql(container, f"""SELECT 'clients='||COUNT(*) FROM {APP}.clients;
SELECT 'policies='||COUNT(*) FROM {APP}.policies;
SELECT 'claims='||COUNT(*) FROM {APP}.claims;
SELECT 'payments='||COUNT(*) FROM {APP}.payments;
SELECT 'settlements='||COUNT(*) FROM {APP}.payments WHERE payment_type='CLAIM_SETTLEMENT';
SELECT 'audit='||COUNT(*) FROM {APP}.transaction_audit;""", PDB)
    res = {}
    for ln in out.splitlines():
        m = re.match(r"^(\w+)=(\d+)$", ln.strip())
        if m:
            res[m.group(1)] = int(m.group(2))
    return res


def finish(run: Run, result: dict) -> dict:
    result.update({"run_id": run.run_id, "scenario": run.scenario,
                   "rto_target_seconds": RTO_TARGET_S, "rpo_target_seconds": RPO_TARGET_S})
    if result.get("rto_seconds") is not None:
        result["rto_met"] = result["rto_seconds"] <= RTO_TARGET_S
    if result.get("rpo", {}).get("rpo_seconds") is not None:
        result["rpo_met"] = result["rpo"]["rpo_seconds"] <= RPO_TARGET_S
    result["timeline"] = run.events
    run._live({"event": "end", "verified": bool(result.get("verified")), "rto_seconds": result.get("rto_seconds"),
               "mttd_seconds": result.get("mttd_seconds"), "rman_seconds": result.get("rman_seconds"),
               "rpo_seconds": result.get("rpo", {}).get("rpo_seconds"), "lost_commits": result.get("rpo", {}).get("lost_commits")})
    with open(os.path.join(run.dir, "result.json"), "w") as f:
        json.dump(result, f, indent=2)
    os.makedirs(os.path.join(ROOT, "evidence", "metrics"), exist_ok=True)
    with open(os.path.join(ROOT, "evidence", "metrics", "dr_results.jsonl"), "a") as f:
        f.write(json.dumps({k: v for k, v in result.items() if k != "timeline"}) + "\n")
    v = "PASS" if result.get("verified") else "FAIL"
    notify("RECOVERED" if result.get("verified") else "RECOVERY_FAILED", run.scenario,
           f"RTO {result.get('rto_seconds')} s, RPO {result.get('rpo', {}).get('rpo_seconds')} s, "
           f"lost {result.get('rpo', {}).get('lost_commits')}", dict(result))
    print(f"\n\033[1;32m[{run.scenario}] {v}\033[0m  MTTD={result.get('mttd_seconds')}s  "
          f"RTO={result.get('rto_seconds')}s (target {RTO_TARGET_S}s)  RMAN={result.get('rman_seconds')}s  "
          f"RPO={result.get('rpo', {}).get('rpo_seconds')}s lost={result.get('rpo', {}).get('lost_commits')} "
          f"(target {RPO_TARGET_S}s)\n  evidence: {os.path.relpath(run.dir, ROOT)}\n", flush=True)
    return result


# --------------------------------------------------------------------------- scenario B
def scenario_b() -> dict:
    run = Run("B_datafile_loss")
    file_no = sql_value(PRIMARY, "SELECT file# FROM v$datafile WHERE name LIKE '%tbs_insurance_data01.dbf';")
    path = sql_value(PRIMARY, f"SELECT name FROM v$datafile WHERE file# = {file_no};")
    run.log(f"target: datafile {file_no} {path} (CLAIMS, POLICIES, PAYMENTS data)")
    run.log("taking a fresh archivelog backup so the datafile backup chain is current")
    run_backup_job("archivelog")
    before = counts(PRIMARY)
    stream = Stream(run)
    stream.wait_for(5)
    run.log(f"business workload running ({len(stream.entries())} commits so far)")

    t_incident = now()
    sh(["docker", "exec", PRIMARY, "rm", "-f", path], check=True)
    run.log(f"INCIDENT: datafile {file_no} deleted at OS level (simulated disk failure)")

    # Health probe: what a monitoring agent would run every few seconds.
    while True:
        sql(PRIMARY, "ALTER SYSTEM CHECK DATAFILES;")
        err = sql_value(PRIMARY, f"SELECT NVL(error,'OK') FROM v$datafile_header WHERE file# = {file_no};")
        if err != "OK":
            break
        time.sleep(1)
    t_detect = now()
    run.log(f"DETECTED by health probe: v$datafile_header.error = '{err}'")

    run.save("offline", sql(PRIMARY, f"ALTER DATABASE DATAFILE {file_no} OFFLINE;", PDB))
    run.log("datafile taken OFFLINE, rest of the database stays open")
    rc, out, rman_s = rman(run, "restore_datafile", PRIMARY,
                           f"RESTORE DATAFILE {file_no};\nRECOVER DATAFILE {file_no};", sysbackup=True)
    run.log(f"RMAN RESTORE + RECOVER DATAFILE {file_no} as SYSBACKUP: rc={rc} in {rman_s:.1f}s")
    run.save("online", sql(PRIMARY, f"ALTER DATABASE DATAFILE {file_no} ONLINE;", PDB))
    t_restored = now()
    run.log("datafile back ONLINE, service restored")
    stream.wait_for(len(stream.entries()) + 3, timeout=30)
    stream.stop()

    after = counts(PRIMARY)
    rpo = ledger_rpo(stream, PRIMARY, t_incident)
    verified = rc == 0 and rpo["lost_commits"] == 0 and after["clients"] == before["clients"] \
        and after["claims"] == before["claims"]
    run.log(f"verification: counts before={before} after={after} ledger={rpo}")
    return finish(run, {
        "incident": "datafile loss (media failure)", "recovery": "RESTORE/RECOVER DATAFILE, online",
        "t_incident": iso(t_incident), "t_detected": iso(t_detect), "t_restored": iso(t_restored),
        "mttd_seconds": round(t_detect - t_incident, 1), "rto_seconds": round(t_restored - t_detect, 1),
        "rman_seconds": round(rman_s, 1), "rpo": rpo, "counts_before": before, "counts_after": after,
        "verified": verified})


# --------------------------------------------------------------------------- scenario C
def scenario_c() -> dict:
    run = Run("C_pitr_human_error")
    run.log("taking a fresh archivelog backup (baseline for the drill)")
    run_backup_job("archivelog")
    stream = Stream(run)
    stream.wait_for(5)
    before = counts(PRIMARY)
    good_scn = sql_value(PRIMARY, "SELECT current_scn FROM v$database;")
    t_good = now()
    run.log(f"last known good point: SCN {good_scn}; settlements={before['settlements']}")
    stream.wait_for(len(stream.entries()) + 3)  # legitimate work after the good point (will be rolled back)

    t_incident = now()
    run.save("human_error", sql(PRIMARY, f"DELETE FROM {APP}.payments WHERE payment_type = 'CLAIM_SETTLEMENT';\nCOMMIT;", PDB))
    run.log("INCIDENT: operator ran DELETE FROM payments WHERE payment_type='CLAIM_SETTLEMENT' and COMMITTED")

    # Detection: the nightly/near-real-time business integrity check.
    while True:
        n = sql_value(PRIMARY, f"SELECT COUNT(*) FROM {APP}.payments WHERE payment_type='CLAIM_SETTLEMENT';", PDB)
        if n.isdigit() and int(n) < before["settlements"]:
            break
        time.sleep(1)
    t_detect = now()
    run.log(f"DETECTED by integrity check: settlements {before['settlements']} -> {n}")
    stream.stop()

    run.save("close_pdb", sql(PRIMARY, f"ALTER PLUGGABLE DATABASE {PDB} CLOSE IMMEDIATE;"))
    run.log(f"PDB {PDB} closed (CDB and other PDBs stay open)")
    rc, out, rman_s = rman(run, "pdb_pitr", PRIMARY, f"""RUN {{
  SET UNTIL SCN {good_scn};
  RESTORE PLUGGABLE DATABASE {PDB};
  RECOVER PLUGGABLE DATABASE {PDB};
}}
ALTER PLUGGABLE DATABASE {PDB} OPEN RESETLOGS;""", sysbackup=True)
    t_restored = now()
    run.log(f"RMAN PDB point-in-time recovery to SCN {good_scn}: rc={rc} in {rman_s:.1f}s; PDB open RESETLOGS")

    after = counts(PRIMARY)
    rpo = ledger_rpo(stream, PRIMARY, t_incident)
    # For PITR the "loss" is by design: everything after the good SCN is rolled back.
    rpo["note"] = "PITR rolls back to the chosen SCN; lost_commits = legitimate work between that SCN and the error"
    rpo["rewind_window_seconds"] = round(t_incident - t_good, 1)
    verified = rc == 0 and after["settlements"] == before["settlements"]
    # Lesson learned (see docs/runbooks/05): a PDB RESETLOGS starts a new PDB
    # incarnation; a later CDB-wide recovery from backups taken BEFORE it stops
    # at the PITR SCN (ORA-01196). Oracle's guidance: back up right after PITR.
    run.log("post-PITR protection: new Level 0 backup of the new PDB incarnation")
    post_rc = run_backup_job("level0")
    run.log(f"post-PITR Level 0 backup exit code {post_rc}")
    run.log(f"verification: settlements restored {after['settlements']}/{before['settlements']}; ledger={rpo}")
    return finish(run, {
        "incident": "accidental mass DELETE + COMMIT (human error)", "recovery": "RMAN PDB PITR (SET UNTIL SCN)",
        "good_scn": int(good_scn), "t_incident": iso(t_incident), "t_detected": iso(t_detect),
        "t_restored": iso(t_restored), "mttd_seconds": round(t_detect - t_incident, 1),
        "rto_seconds": round(t_restored - t_detect, 1), "rman_seconds": round(rman_s, 1), "rpo": rpo,
        "counts_before": before, "counts_after": after, "verified": verified})


# --------------------------------------------------------------------------- scenario A
def scenario_a(gap_seconds: int) -> dict:
    run = Run("A_site_disaster")
    stream = Stream(run)
    stream.wait_for(5)
    run.log(f"business workload running ({len(stream.entries())} commits); scheduled archivelog backup + SHA-256 sync now")
    run_backup_job("archivelog")
    run.log(f"backup done: commits up to #{len(stream.entries())} are protected in the separate copy")
    run.log(f"business keeps working for {gap_seconds}s after the last backup (this is the exposure window)")
    time.sleep(gap_seconds)
    before = counts(PRIMARY)

    t_incident = now()
    sh(["docker", "kill", PRIMARY], check=True)
    run.log("INCIDENT: primary server lost (container killed, its disks considered destroyed)")
    stream.stop()

    while sh(["docker", "exec", PRIMARY, "true"]).returncode == 0:
        time.sleep(1)
    t_detect = now()
    run.log("DETECTED: primary unreachable; disaster declared, recovery starts on the recovery server")

    sh(["docker", "compose", "--profile", "recovery", "rm", "-sf", "db-recovery"], check=False)
    sh(["docker", "volume", "rm", "-f", "oracleresilience_db_recovery_data"], check=False)
    sh(["docker", "compose", "--profile", "recovery", "up", "-d", "db-recovery"], check=True)
    boot_s = wait_healthy(RECOVERY)
    run.log(f"recovery server up and empty instance ready in {boot_s:.1f}s")

    autob = sorted(f for f in os.listdir(os.path.join(ROOT, "backups", "secondary")) if f.startswith("autobackup_c-"))[-1]
    dbid = autob.split("-")[1]
    run.log(f"using ONLY the separate copy: latest controlfile autobackup {autob} (DBID {dbid})")
    # The recovery server must start EMPTY: its own template database files
    # (same image -> same DBID) would otherwise be mistaken for our redo.
    run.save("wipe_and_nomount", sql(RECOVERY, "SHUTDOWN ABORT;") + sh(["docker", "exec", RECOVERY, "bash", "-c",
             "rm -f /opt/oracle/oradata/FREE/*.dbf /opt/oracle/oradata/FREE/*.log /opt/oracle/oradata/FREE/*.ctl "
             "/opt/oracle/oradata/FREE/FREEPDB1/* /opt/oracle/oradata/FREE/pdbseed/* $ORACLE_HOME/dbs/arch*"]).stdout
             + sql(RECOVERY, "STARTUP NOMOUNT;"))
    t_rman0 = now()
    rc1, _, _ = rman(run, "restore_controlfile", RECOVERY, f"""SET DBID {dbid};
RESTORE CONTROLFILE FROM '/backups/secondary/{autob}';
ALTER DATABASE MOUNT;
CATALOG START WITH '/backups/secondary/' NOPROMPT;""", sysbackup=False)
    last_seq = sql_value(RECOVERY, "SELECT MAX(sequence#) FROM v$backup_redolog;")
    run.log(f"newest archived redo in the separate copy: sequence {last_seq} -> incomplete recovery UNTIL SEQUENCE {int(last_seq) + 1}")
    rc2, out2, _ = rman(run, "restore_recover_database", RECOVERY, f"""RUN {{
  SET UNTIL SEQUENCE {int(last_seq) + 1} THREAD 1;
  RESTORE DATABASE;
  RECOVER DATABASE;
}}""", sysbackup=False)
    recover_ok = rc2 == 0
    rc3, _, _ = rman(run, "open_resetlogs", RECOVERY, "ALTER DATABASE OPEN RESETLOGS;", sysbackup=False)
    rman_s = now() - t_rman0
    run.save("open_pdbs", sql(RECOVERY, "ALTER PLUGGABLE DATABASE ALL OPEN;\nSELECT name, open_mode FROM v$pdbs;"))
    t_restored = now()
    run.log(f"database rebuilt and OPEN on db-recovery (restore controlfile rc={rc1}, recover ok={recover_ok}, open rc={rc3})")

    after = counts(RECOVERY)
    rpo = ledger_rpo(stream, RECOVERY, t_incident)
    rpo["exposure_window_seconds"] = gap_seconds
    verified = rc1 == 0 and recover_ok and rc3 == 0 and after.get("clients", 0) >= 2000
    run.log(f"verification on recovered DB: {after}; ledger={rpo}")
    run.log("primary left stopped (site lost). Bring it back with: docker compose up -d db-primary")
    return finish(run, {
        "incident": "total loss of the primary server", "recovery": "full restore on db-recovery from the separate copy only",
        "t_incident": iso(t_incident), "t_detected": iso(t_detect), "t_restored": iso(t_restored),
        "mttd_seconds": round(t_detect - t_incident, 1), "rto_seconds": round(t_restored - t_detect, 1),
        "recovery_server_boot_seconds": round(boot_s, 1), "rman_seconds": round(rman_s, 1), "rpo": rpo,
        "counts_before_incident": before, "counts_after": after, "verified": verified})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario", choices=["A", "B", "C", "all"])
    ap.add_argument("--gap", type=int, default=60, help="Scenario A: seconds of work after the last backup")
    args = ap.parse_args()
    results = []
    order = {"B": [scenario_b], "C": [scenario_c], "A": [lambda: scenario_a(args.gap)],
             "all": [scenario_b, scenario_c, lambda: scenario_a(args.gap)]}[args.scenario]
    for fn in order:
        results.append(fn())
    return 0 if all(r.get("verified") for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
