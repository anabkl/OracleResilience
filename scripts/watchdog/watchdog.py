#!/usr/bin/env python3
"""Atlas Assurance — database watchdog (the on-call robot of the DBA team).

Nobody clicks anything: this service runs all the time next to production and
watches Oracle every 2 seconds. When something breaks, it opens an incident on
its own, pages the on-call manager on WhatsApp and, depending on the failure,
repairs it alone or waits for a human decision.

What it checks (one cycle every POLL seconds, ~50 ms of database work):
  1. media     ALTER SYSTEM CHECK DATAFILES + v$datafile_header.error
               -> a datafile vanished or became unreadable (disk failure)
  2. integrity row counts of CLIENTS, POLICIES, CLAIMS, PAYMENTS compared with
               the previous cycle. The business only ever adds rows, so a
               sudden drop of thousands of rows is a mass DELETE (human error)
  3. service   can production be reached at all

What it does:
  datafile loss  SAFE CASE, automatic: datafile OFFLINE -> RMAN RESTORE +
                 RECOVER DATAFILE (as SYSBACKUP) -> ONLINE. Complete recovery,
                 no data loss, the rest of the database stays open.
  mass delete    HUMAN DECISION: the fix (PDB point-in-time recovery) rewinds
                 every table of the PDB, so a person must approve it. The
                 watchdog finds the exact bad transaction with Flashback Version
                 Query (XID + commit SCN), proposes to restore to the SCN just
                 before it, and waits for "OK" on WhatsApp from the on-call
                 manager OR "APPROVE" typed in the ops platform.
  unreachable    pages the manager (site-disaster runbook = human decision).

Every incident is recorded in evidence/incidents/<INC-id>/ (live.jsonl event
stream read by the ops platform, step logs, result.json, the list of customer
transactions to re-enter) and appended to evidence/metrics/incidents.jsonl.

Usage:  .venv/bin/python3 scripts/watchdog/watchdog.py      (scripts/platform.sh starts it)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone

import oracledb

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts", "alerting"))
import whatsapp  # noqa: E402


def load_env() -> dict:
    env = {}
    path = os.path.join(ROOT, ".env")
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    env.update(os.environ)
    return env


ENV = load_env()
PRIMARY = ENV.get("ORACLE_CONTAINER_NAME", "oracleresilience-db-primary")
PORT = ENV.get("ORACLE_HOST_PORT", "1521")
CDB = ENV.get("ORACLE_CDB_SID", "FREE")
PDB = ENV.get("ORACLE_PDB_NAME", "FREEPDB1")
APP = ENV.get("APP_SCHEMA_USER", "insurance_app").upper()
SECRETS = [v for k, v in ENV.items() if k.endswith("_PASSWORD") and v]
POLL = float(ENV.get("WATCHDOG_POLL_SECONDS", "2"))
TABLES = ["CLIENTS", "POLICIES", "CLAIMS", "PAYMENTS"]
DROP_MIN_ROWS = int(ENV.get("WATCHDOG_DROP_MIN_ROWS", "200"))     # a drop smaller than this is not an incident
APPROVAL_TIMEOUT = int(ENV.get("WATCHDOG_APPROVAL_TIMEOUT_SECONDS", "1800"))
RTO_TARGET_S = int(ENV.get("RTO_TARGET_MINUTES", "15")) * 60
RPO_TARGET_S = int(ENV.get("RPO_TARGET_MINUTES", "5")) * 60
INC_ROOT = os.path.join(ROOT, "evidence", "incidents")
STATE = os.path.join(INC_ROOT, "watchdog_state.json")
LEDGER = os.path.join(ROOT, "evidence", "atlas", "ledger.jsonl")
APPROVE_WORDS = {"OK", "OKAY", "YES", "APPROVE", "APPROVED", "GO"}
KIND_NAMES = {"datafile_loss": "Disk failure (datafile lost)", "mass_delete": "Human error (mass DELETE)",
              "unreachable": "Production unreachable"}


def now() -> float:
    return time.time()


def iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="milliseconds")


def mask(text: str) -> str:
    for s in SECRETS:
        text = text.replace(s, "********")
    return text


def say(msg: str):
    print(f"\033[1;34m[watchdog]\033[0m {datetime.now().strftime('%H:%M:%S')}  {msg}", flush=True)


def notify(status: str, inc: "Incident", message: str, result: dict | None = None, extra: dict | None = None):
    """Same webhook as the backup jobs and the DR Lab: the alert receiver logs it and pages WhatsApp."""
    url = ENV.get("NOTIFY_WEBHOOK_URL")
    if not url:
        return
    body = {"project": "Atlas Assurance", "status": status, "job_type": f"incident_{inc.kind}", "scenario": inc.kind,
            "incident_id": inc.id, "message": mask(message), **(extra or {})}
    if result is not None:
        body["result"] = json.loads(mask(json.dumps(result)))
    try:
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=5).close()
    except Exception as err:
        say(f"alert receiver not reachable ({err}); incident continues")


# --------------------------------------------------------------------------- database access
def connect(service: str) -> oracledb.Connection:
    """SYSDBA over the listener: the watchdog is the DBA team's agent (like an Enterprise Manager agent)."""
    return oracledb.connect(user="sys", password=ENV["ORACLE_SYS_PASSWORD"], dsn=f"localhost:{PORT}/{service}",
                            mode=oracledb.AUTH_MODE_SYSDBA, tcp_connect_timeout=3)


def sh(args, stdin: str | None = None, timeout: int = 1800) -> subprocess.CompletedProcess:
    return subprocess.run(args, input=stdin, capture_output=True, text=True, timeout=timeout)


def rman(inc: "Incident", name: str, script: str) -> tuple[int, str, float]:
    connect_line = f'connect target "{ENV["BACKUP_OPERATOR_USER"]}/{ENV["BACKUP_OPERATOR_PASSWORD"]} AS SYSBACKUP"\n'
    t0 = now()
    p = sh(["docker", "exec", "-i", PRIMARY, "rman"], connect_line + script + "\nexit\n")
    dt = now() - t0
    inc.save(f"rman_{name}", f"-- RMAN script --\n{script}\n-- output ({dt:.1f}s, rc={p.returncode}) --\n{p.stdout}{p.stderr}")
    return p.returncode, p.stdout + p.stderr, dt


class Probe:
    """Keeps two SYSDBA sessions (CDB root and the PDB) and reconnects when Oracle comes back."""

    def __init__(self):
        self.root = None
        self.pdb = None

    def close(self):
        for c in (self.root, self.pdb):
            try:
                if c is not None:
                    c.close()
            except Exception:
                pass
        self.root = self.pdb = None

    def check(self) -> dict:
        """One health cycle. Never raises: returns {'ok':..., 'error':...}."""
        res = {"t": now(), "reachable": False, "file_errors": [], "counts": {}, "scn": None, "error": None}
        try:
            # A NEW session for every media check: a long-lived server process keeps its datafiles
            # open, and on Linux a deleted file stays readable through an open descriptor, so an
            # old session would report a lost file as healthy. (Same reason Oracle's own checker
            # re-opens files.) Cost: one local login, ~50 ms.
            if self.root is not None:
                try:
                    self.root.close()
                except Exception:
                    pass
            self.root = connect(CDB)
            cur = self.root.cursor()
            cur.execute("ALTER SYSTEM CHECK DATAFILES")
            cur.execute("SELECT h.file#, d.name, h.error FROM v$datafile_header h JOIN v$datafile d ON d.file# = h.file# "
                        "WHERE h.error IS NOT NULL")
            res["file_errors"] = [{"file": f, "name": n, "error": e} for f, n, e in cur.fetchall()]
            cur.execute("SELECT current_scn FROM v$database")
            res["scn"] = int(cur.fetchone()[0])
            res["reachable"] = True
        except Exception as err:
            res["error"] = str(err).splitlines()[0]
            self.close()
            return res
        if res["file_errors"]:
            return res
        try:
            if self.pdb is None:
                self.pdb = connect(PDB)
            cur = self.pdb.cursor()
            sel = ", ".join(f"(SELECT COUNT(*) FROM {APP}.{t})" for t in TABLES)
            cur.execute(f"SELECT {sel} FROM dual")
            res["counts"] = dict(zip(TABLES, [int(x) for x in cur.fetchone()]))
        except Exception as err:
            res["error"] = str(err).splitlines()[0]
            try:
                self.pdb.close()
            except Exception:
                pass
            self.pdb = None
        return res


# --------------------------------------------------------------------------- incidents
class Incident:
    def __init__(self, kind: str):
        self.kind = kind
        self.id = f"INC-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
        self.dir = os.path.join(INC_ROOT, f"{self.id}_{kind}")
        os.makedirs(self.dir, exist_ok=True)
        self.live = os.path.join(self.dir, "live.jsonl")
        self.events: list[str] = []
        self.step = 0
        self._live({"event": "start", "scenario": kind, "kind": kind, "run_id": os.path.basename(self.dir),
                    "incident_id": self.id, "name": KIND_NAMES.get(kind, kind)})

    def _live(self, rec: dict):
        with open(self.live, "a") as f:
            f.write(json.dumps({"t": iso(now()), **rec}) + "\n")

    def log(self, msg: str, **extra):
        msg = mask(msg)
        self.events.append(f"{iso(now())}  {msg}")
        say(f"\033[1;33m{self.id}\033[0m {msg}")
        self._live({"event": "log", "msg": msg, **extra})

    def save(self, name: str, text: str):
        self.step += 1
        with open(os.path.join(self.dir, f"{self.step:02d}_{name}.log"), "w") as f:
            f.write(mask(text))

    def finish(self, result: dict) -> dict:
        result.update({"run_id": os.path.basename(self.dir), "incident_id": self.id, "scenario": self.kind,
                       "rto_target_seconds": RTO_TARGET_S, "rpo_target_seconds": RPO_TARGET_S, "timeline": self.events})
        if result.get("rto_seconds") is not None:
            result["rto_met"] = result["rto_seconds"] <= RTO_TARGET_S
        if result.get("rpo", {}).get("rpo_seconds") is not None:
            result["rpo_met"] = result["rpo"]["rpo_seconds"] <= RPO_TARGET_S
        self._live({"event": "end", "verified": bool(result.get("verified")), "rto_seconds": result.get("rto_seconds"),
                    "mttd_seconds": result.get("mttd_seconds"), "rman_seconds": result.get("rman_seconds"),
                    "decision_seconds": result.get("decision_seconds"),
                    "rpo_seconds": result.get("rpo", {}).get("rpo_seconds"),
                    "lost_commits": result.get("rpo", {}).get("lost_commits")})
        with open(os.path.join(self.dir, "result.json"), "w") as f:
            json.dump(result, f, indent=2)
        os.makedirs(os.path.join(ROOT, "evidence", "metrics"), exist_ok=True)
        with open(os.path.join(ROOT, "evidence", "metrics", "incidents.jsonl"), "a") as f:
            f.write(json.dumps({k: v for k, v in result.items() if k != "timeline"}) + "\n")
        return result


def ledger_since(t_from: float) -> list[dict]:
    """Customer transactions the portal confirmed (ground truth outside the database)."""
    if not os.path.exists(LEDGER):
        return []
    out = []
    with open(LEDGER) as f:
        for line in f:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            t = datetime.fromisoformat(e["committed_at"]).timestamp()
            if t >= t_from:
                e["_t"] = t
                out.append(e)
    return out


def missing_after_recovery(entries: list[dict]) -> list[dict]:
    """Which confirmed customer transactions are not in the database any more."""
    if not entries:
        return []
    with connect(PDB) as c:
        cur = c.cursor()
        lost = []
        for e in entries:
            table, col = {"payment": ("payments", "payment_reference"), "claim": ("claims", "claim_number"),
                          "policy": ("policies", "policy_number"), "ticket": ("support_tickets", "ticket_number")}.get(e["kind"], (None, None))
            if not table:
                continue
            try:
                cur.execute(f"SELECT COUNT(*) FROM {APP}.{table} WHERE {col} = :1", [e["ref"]])
            except oracledb.Error:
                continue
            if cur.fetchone()[0] == 0:
                lost.append(e)
    return lost


def counts_now() -> dict:
    with connect(PDB) as c:
        cur = c.cursor()
        cur.execute("SELECT " + ", ".join(f"(SELECT COUNT(*) FROM {APP}.{t})" for t in TABLES) + " FROM dual")
        return dict(zip(TABLES, [int(x) for x in cur.fetchone()]))


def wait_reachable(timeout: int = 120) -> bool:
    t0 = now()
    while now() - t0 < timeout:
        try:
            counts_now()
            return True
        except Exception:
            time.sleep(2)
    return False


# --------------------------------------------------------------------------- datafile loss (automatic)
def handle_datafile_loss(probe: Probe, check: dict, last_ok: dict):
    inc = Incident("datafile_loss")
    bad = check["file_errors"][0]
    t_incident = last_ok["t"] if last_ok else check["t"]
    t_detect = check["t"]
    before = last_ok.get("counts", {}) if last_ok else {}
    inc.log(f"INCIDENT: datafile {bad['file']} {bad['name']} is unreadable ({bad['error']})")
    inc.log(f"DETECTED by the watchdog media check (CHECK DATAFILES, every {POLL:.0f} s)")
    notify("INCIDENT", inc, f"Datafile {bad['file']} ({os.path.basename(bad['name'])}) lost: {bad['error']}\n"
           "Safe case: no human decision needed (RMAN restore + recover of one file, no data loss expected).")
    probe.close()
    with connect(PDB) as c:
        c.cursor().execute(f"ALTER DATABASE DATAFILE {bad['file']} OFFLINE")
    inc.log(f"datafile {bad['file']} taken OFFLINE, the rest of the database stays open")
    notify("RECOVERING", inc, f"Datafile {bad['file']} offline. RMAN RESTORE + RECOVER DATAFILE {bad['file']} running.")
    rc, _, rman_s = rman(inc, "restore_datafile", f"RESTORE DATAFILE {bad['file']};\nRECOVER DATAFILE {bad['file']};")
    inc.log(f"RMAN RESTORE + RECOVER DATAFILE {bad['file']} as SYSBACKUP: rc={rc} in {rman_s:.1f}s")
    online_ok = False
    if rc == 0:
        with connect(PDB) as c:
            c.cursor().execute(f"ALTER DATABASE DATAFILE {bad['file']} ONLINE")
        online_ok = True
        inc.log(f"datafile {bad['file']} back ONLINE, customers served again")
    t_restored = now()
    time.sleep(4)  # let the portal confirm a few more transactions
    entries = ledger_since(t_incident - 300)
    lost = missing_after_recovery(entries) if online_ok else entries
    after = counts_now() if online_ok else {}
    verified = online_ok and not lost and all(after.get(k, 0) >= v for k, v in before.items())
    rpo = {"lost_commits": len(lost), "rpo_seconds": 0.0 if not lost else round(t_restored - lost[0]["_t"], 1),
           "checked_customer_transactions": len(entries)}
    inc.log(f"verification: {len(entries)} confirmed customer transactions checked, {len(lost)} missing; "
            f"rows before={before} after={after}")
    result = inc.finish({
        "incident": "datafile lost (media failure)", "recovery": "automatic: RESTORE/RECOVER DATAFILE online",
        "t_incident": iso(t_incident), "t_detected": iso(t_detect), "t_restored": iso(t_restored),
        "mttd_seconds": round(t_detect - t_incident, 1), "rto_seconds": round(t_restored - t_detect, 1),
        "rman_seconds": round(rman_s, 1), "rpo": rpo, "counts_before_incident": before, "counts_after": after,
        "verified": verified, "approved_by": "automatic (safe case)"})
    notify("RECOVERED" if verified else "RECOVERY_FAILED", inc, "", result)


# --------------------------------------------------------------------------- mass delete (human decision)
def find_bad_transaction(table: str, from_scn: int) -> dict | None:
    """Flashback Version Query: which transaction deleted the rows, and at which SCN it committed."""
    try:
        with connect(PDB) as c:
            cur = c.cursor()
            cur.execute(f"""SELECT RAWTOHEX(versions_xid), MIN(versions_startscn), COUNT(*)
                              FROM {APP}.{table} VERSIONS BETWEEN SCN :1 AND MAXVALUE
                             WHERE versions_operation = 'D'
                             GROUP BY versions_xid ORDER BY 3 DESC FETCH FIRST 1 ROWS ONLY""", [from_scn])
            row = cur.fetchone()
            if not row:
                return None
            cur.execute("SELECT TO_CHAR(SCN_TO_TIMESTAMP(:1), 'YYYY-MM-DD\"T\"HH24:MI:SS') FROM dual", [row[1]])
            ts = cur.fetchone()[0]
            return {"xid": row[0], "commit_scn": int(row[1]), "rows": int(row[2]), "committed_at": ts}
    except Exception as err:
        say(f"flashback version query failed ({err}); falling back to the last healthy check")
        return None


def wait_for_approval(inc: Incident, since: float) -> tuple[str | None, float | None]:
    """Approval comes from the ops platform (approval.json) or a WhatsApp reply 'OK' from the on-call number."""
    path = os.path.join(inc.dir, "approval.json")
    deadline = since + APPROVAL_TIMEOUT
    next_wa = 0.0
    while now() < deadline:
        if os.path.exists(path):
            try:
                a = json.load(open(path))
                return a.get("by", "ops platform"), now()
            except ValueError:
                pass
        if now() >= next_wa and whatsapp.configured():
            next_wa = now() + 4
            for number, text, _ts in whatsapp.replies_since(since - 5):
                if text.strip().upper().rstrip(".!") in APPROVE_WORDS:
                    return f"WhatsApp reply \"{text.strip()}\" from +{number[:4]}…{number[-2:]}", now()
        time.sleep(1)
    return None, None


def handle_mass_delete(probe: Probe, table: str, prev: dict, cur_check: dict):
    inc = Incident("mass_delete")
    before_n, after_n = prev["counts"][table], cur_check["counts"][table]
    t_detect = cur_check["t"]
    bad = find_bad_transaction(table, prev["scn"])
    if bad:
        target_scn, t_incident = bad["commit_scn"], datetime.fromisoformat(bad["committed_at"] + "+00:00").timestamp()
        inc.log(f"INCIDENT: {bad['rows']:,} rows deleted from {table} by ONE transaction (XID {bad['xid']}), "
                f"committed at SCN {bad['commit_scn']} ({bad['committed_at'][11:19]} UTC)")
    else:
        target_scn, t_incident = prev["scn"], prev["t"]
        inc.log(f"INCIDENT: {before_n - after_n:,} rows deleted from {table} (bad transaction not found in undo; "
                f"using the last healthy check SCN {target_scn})")
    t_incident = min(t_incident, t_detect)
    inc.log(f"DETECTED by the watchdog integrity check: {table} {before_n:,} -> {after_n:,} rows")
    plan = (f"Proposed fix: PDB point-in-time recovery to SCN {target_scn} (just before the bad transaction). "
            f"The customer portal goes offline for about 1 minute; customer work done after "
            f"{datetime.fromtimestamp(t_incident).strftime('%H:%M:%S')} is listed for re-entry.")
    inc.log("WAITING for a human decision: reply OK on WhatsApp or approve in the ops platform", plan=plan,
            target_scn=target_scn)
    t_ask = now()
    notify("INCIDENT", inc, f"{(bad['rows'] if bad else before_n - after_n):,} rows deleted from {table} and committed "
           f"({'transaction ' + bad['xid'] if bad else 'transaction unknown'}).\n{plan}",
           extra={"approval": True})
    who, t_approved = wait_for_approval(inc, t_ask)
    if not who:
        inc.log("no approval within the time limit: incident left OPEN for the DBA team")
        inc.finish({"incident": "accidental mass DELETE", "verified": False, "t_detected": iso(t_detect),
                    "approved_by": None})
        notify("RECOVERY_FAILED", inc, "No approval received: nothing was changed. The DBA team must decide.", None)
        return
    inc.log(f"APPROVED by {who} after {t_approved - t_detect:.0f} s")
    notify("RECOVERING", inc, f"Approved by {who}.\nRestoring {PDB} to SCN {target_scn}. Customer portal offline for ~1 min.")
    probe.close()
    t_close = now()
    with connect(CDB) as c:
        c.cursor().execute(f"ALTER PLUGGABLE DATABASE {PDB} CLOSE IMMEDIATE")
    inc.log(f"PDB {PDB} closed (CDB and other PDBs stay open)")
    rc, _, rman_s = rman(inc, "pdb_pitr", f"""RUN {{
  SET UNTIL SCN {target_scn};
  RESTORE PLUGGABLE DATABASE {PDB};
  RECOVER PLUGGABLE DATABASE {PDB};
}}
ALTER PLUGGABLE DATABASE {PDB} OPEN RESETLOGS;""")
    t_restored = now()
    inc.log(f"RMAN PDB point-in-time recovery to SCN {target_scn}: rc={rc} in {rman_s:.1f}s; PDB open RESETLOGS")
    ok = rc == 0 and wait_reachable(60)
    after = counts_now() if ok else {}
    entries = ledger_since(t_incident - 1)
    lost = missing_after_recovery(entries) if ok else entries
    with open(os.path.join(inc.dir, "customer_transactions_to_reenter.jsonl"), "w") as f:
        for e in lost:
            f.write(json.dumps({k: v for k, v in e.items() if k != "_t"}) + "\n")
    verified = ok and after.get(table, 0) >= before_n
    rpo = {"lost_commits": len(lost), "rpo_seconds": round(t_close - t_incident, 1) if lost else 0.0,
           "note": "PITR rewinds to just before the bad transaction; customer work after it is re-entered from the portal ledger"}
    inc.log(f"verification: {table} back to {after.get(table, 0):,} rows (before the error: {before_n:,}); "
            f"{len(lost)} customer transactions to re-enter")
    inc.log("post-PITR protection: new Level 0 backup of the new PDB incarnation")
    post = 0 if ENV.get("WATCHDOG_POST_PITR_BACKUP", "1") == "0" else subprocess.run([os.path.join(ROOT, "scripts/backup/run_backup_job.sh"), "level0"],
                          env={**os.environ, "OR_JOB_CONTEXT": "incident"}, stdout=subprocess.DEVNULL,
                          stderr=subprocess.STDOUT).returncode
    inc.log(f"post-PITR Level 0 backup exit code {post}")
    result = inc.finish({
        "incident": "accidental mass DELETE + COMMIT (human error)", "recovery": "approved RMAN PDB PITR (SET UNTIL SCN)",
        "bad_transaction": bad, "target_scn": target_scn, "approved_by": who,
        "t_incident": iso(t_incident), "t_detected": iso(t_detect), "t_approved": iso(t_approved), "t_restored": iso(t_restored),
        "mttd_seconds": round(t_detect - t_incident, 1), "decision_seconds": round(t_approved - t_detect, 1),
        "rto_seconds": round(t_restored - t_detect, 1), "technical_recovery_seconds": round(t_restored - t_approved, 1),
        "portal_downtime_seconds": round(t_restored - t_close, 1), "rman_seconds": round(rman_s, 1), "rpo": rpo,
        "counts_before_incident": prev["counts"], "counts_after": after, "verified": verified})
    notify("RECOVERED" if verified else "RECOVERY_FAILED", inc, "", result)


# --------------------------------------------------------------------------- production unreachable
def handle_unreachable(probe: Probe, first_fail: dict, last_ok: dict | None):
    inc = Incident("unreachable")
    t_incident = last_ok["t"] if last_ok else first_fail["t"]
    inc.log(f"INCIDENT: production database unreachable ({first_fail['error']})")
    inc.log("DETECTED by the watchdog service check (3 failed checks in a row)")
    notify("INCIDENT", inc, f"Production database unreachable: {first_fail['error']}\n"
           "Human decision: wait for the server or run the site-disaster runbook (rebuild on the recovery server).",
           extra={"approval": False, "manual": True})
    while True:
        c = probe.check()
        if c["reachable"] and c["counts"]:
            break
        time.sleep(POLL)
    t_back = now()
    inc.log("production reachable again, service back")
    result = inc.finish({"incident": "production unreachable", "recovery": "service came back",
                         "t_incident": iso(t_incident), "t_detected": iso(first_fail["t"]), "t_restored": iso(t_back),
                         "mttd_seconds": round(first_fail["t"] - t_incident, 1), "rto_seconds": round(t_back - first_fail["t"], 1),
                         "rpo": {}, "counts_after": c["counts"], "verified": True})
    notify("RECOVERED", inc, "", result)


# --------------------------------------------------------------------------- main loop
def write_state(state: dict):
    os.makedirs(INC_ROOT, exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f)
    os.replace(tmp, STATE)


def main() -> int:
    os.makedirs(INC_ROOT, exist_ok=True)
    probe = Probe()
    prev, last_ok, fails, checks = None, None, [], 0
    say(f"watching {PRIMARY} ({PDB}) every {POLL:.0f} s: media, integrity of {', '.join(TABLES)}, service")
    while True:
        c = probe.check()
        checks += 1
        healthy = c["reachable"] and not c["file_errors"] and bool(c["counts"])
        write_state({"status": "watching", "pid": os.getpid(), "last_check": iso(c["t"]), "checks": checks,
                     "healthy": healthy, "counts": c["counts"], "scn": c["scn"], "error": c["error"],
                     "poll_seconds": POLL, "incident": None})
        try:
            if c["file_errors"]:
                write_state({"status": "incident", "pid": os.getpid(), "last_check": iso(c["t"]), "checks": checks,
                             "healthy": False, "incident": "datafile_loss", "poll_seconds": POLL})
                handle_datafile_loss(probe, c, last_ok)
                prev, last_ok, fails = None, None, []
                continue
            if not c["reachable"]:
                fails.append(c)
                if len(fails) == 3:
                    write_state({"status": "incident", "pid": os.getpid(), "last_check": iso(c["t"]), "checks": checks,
                                 "healthy": False, "incident": "unreachable", "poll_seconds": POLL})
                    handle_unreachable(probe, fails[0], last_ok)
                    prev, last_ok, fails = None, None, []
                time.sleep(POLL)
                continue
            fails = []
            if c["counts"] and prev and prev["counts"]:
                for t in TABLES:
                    drop = prev["counts"][t] - c["counts"].get(t, prev["counts"][t])
                    if drop >= max(DROP_MIN_ROWS, prev["counts"][t] // 200):
                        write_state({"status": "incident", "pid": os.getpid(), "last_check": iso(c["t"]),
                                     "checks": checks, "healthy": False, "incident": "mass_delete", "poll_seconds": POLL})
                        handle_mass_delete(probe, t, prev, c)
                        c = {"counts": {}}
                        break
            if c.get("counts"):
                prev = last_ok = c
            else:
                prev = last_ok = None
        except Exception as err:  # the watchdog must never die silently
            say(f"\033[1;31mERROR while handling an incident: {mask(str(err))}\033[0m")
            probe.close()
            prev = last_ok = None
        time.sleep(POLL)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        write_state({"status": "stopped", "last_check": iso(now())})
        say("stopped")
