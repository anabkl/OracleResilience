"""Incident Room: live state of the platform for the console page.

Read side (GET /api/live/state, polled every second by the page):
  servers      container state (docker inspect) + database open mode (read-only
               C##RESILIENCE_MONITOR login) for production and the recovery server
  run          the latest DR Lab run, read from evidence/dr-lab/<run>/live.jsonl:
               recovery stages, event log, RTO stopwatch, business traffic (ledger)
  alert_log    filtered tail of the Oracle alert log of the active server
               (restores, media recovery of each archived log, OPEN RESETLOGS...)
  whatsapp     the last messages sent to the on-call phone (evidence/alerts/whatsapp.jsonl)
  backups      last scheduled job + separate copy summary

Write side: only predefined operations, each with a typed confirmation
(CLAUDE.md rule 6): run DR scenario B, C or A through scripts/dr/run_scenario.sh,
and restart the production container after a site disaster. Nothing from the
request reaches a shell: the scenario id is checked against a fixed set.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import oracledb
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.config import REPO_ROOT, settings
from app.security import require_auth

router = APIRouter(prefix="/api/live", tags=["live"], dependencies=[Depends(require_auth)])

DR_DIR = REPO_ROOT / "evidence" / "dr-lab"
INC_DIR = REPO_ROOT / "evidence" / "incidents"
WATCHDOG_STATE = INC_DIR / "watchdog_state.json"
PORTAL_LEDGER = REPO_ROOT / "evidence" / "atlas" / "ledger.jsonl"
PORTAL_HEALTH = "http://127.0.0.1:8080/api/health"
ALERTS = REPO_ROOT / "evidence" / "alerts" / "alerts.jsonl"
WHATSAPP = REPO_ROOT / "evidence" / "alerts" / "whatsapp.jsonl"
JOBS = REPO_ROOT / "evidence" / "metrics" / "job_history.jsonl"
RUN_SCENARIO = REPO_ROOT / "scripts" / "dr" / "run_scenario.sh"
ALERT_LOG = "/opt/oracle/diag/rdbms/free/FREE/trace/alert_FREE.log"


def _env(key: str, default: str) -> str:
    if os.environ.get(key):
        return os.environ[key]
    env = REPO_ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith(key + "="):
                return line.split("=", 1)[1].strip().strip('"').strip("'") or default
    return default


RECOVERY_CONTAINER = _env("ORACLE_RECOVERY_CONTAINER", "oracleresilience-db-recovery")
RECOVERY_PORT = int(_env("ORACLE_RECOVERY_HOST_PORT", "1523"))
OPENWA_HEALTH = _env("OPENWA_URL", "http://localhost:2785/api").rstrip("/") + "/health"

SCENARIOS = {
    "B": {"name": "Disk failure", "what": "A datafile is deleted while the business works. Online repair on production.",
          "confirm": "RUN B"},
    "C": {"name": "Human error", "what": "Someone deletes 16,000 settlements and commits. Point-in-time recovery of the PDB.",
          "confirm": "RUN C"},
    "A": {"name": "Site disaster", "what": "The production server is destroyed. Rebuild on the recovery server from the separate copy only.",
          "confirm": "RUN A"},
}

# (key, label, substring of the dr_lab log line that completes the stage)
STAGES = {
    "B": [("traffic", "Business running", "business workload running"),
          ("incident", "Incident", "INCIDENT"),
          ("detect", "Detected", "DETECTED"),
          ("isolate", "File offline", "taken OFFLINE"),
          ("restore", "RMAN restore + recover", "RMAN RESTORE + RECOVER"),
          ("open", "Service back", "back ONLINE"),
          ("verify", "Verified", "verification")],
    "C": [("traffic", "Last good point", "last known good point"),
          ("incident", "Incident", "INCIDENT"),
          ("detect", "Detected", "DETECTED"),
          ("isolate", "PDB closed", "closed (CDB"),
          ("restore", "RMAN point-in-time recovery", "point-in-time recovery to SCN"),
          ("open", "Post-PITR Level 0", "post-PITR Level 0 backup exit"),
          ("verify", "Verified", "verification")],
    "A": [("traffic", "Last backup copied", "backup done"),
          ("incident", "Incident", "INCIDENT"),
          ("detect", "Detected", "DETECTED"),
          ("isolate", "Recovery server up", "recovery server up"),
          ("restore", "Control file from the copy", "newest archived redo"),
          ("recover", "Restore datafiles + apply archived logs", "database rebuilt and OPEN"),
          ("open", "OPEN RESETLOGS", "database rebuilt and OPEN"),
          ("verify", "Verified", "verification")],
}

# Real incidents opened by the watchdog (scripts/watchdog/watchdog.py), keyed by kind
STAGES["datafile_loss"] = [("incident", "Incident", "INCIDENT"),
                           ("detect", "Detected by watchdog", "DETECTED"),
                           ("isolate", "File offline", "taken OFFLINE"),
                           ("restore", "RMAN restore + recover", "RMAN RESTORE + RECOVER"),
                           ("open", "Customers served again", "back ONLINE"),
                           ("verify", "Verified", "verification")]
STAGES["mass_delete"] = [("incident", "Bad txn found", "INCIDENT"),
                         ("detect", "Detected", "DETECTED"),
                         ("decide", "Approved", "APPROVED"),
                         ("isolate", "PDB closed", "closed (CDB"),
                         ("restore", "RMAN PITR", "point-in-time recovery to SCN"),
                         ("verify", "Verified", "verification"),
                         ("open", "New Level 0", "post-PITR Level 0 backup exit")]
STAGES["unreachable"] = [("incident", "Incident", "INCIDENT"),
                         ("detect", "Detected by watchdog", "DETECTED"),
                         ("open", "Service back", "reachable again")]
KIND_NAMES = {"datafile_loss": "Disk failure (datafile lost)", "mass_delete": "Human error (mass DELETE)",
              "unreachable": "Production unreachable"}

ALERT_PATTERNS = re.compile(
    r"(Media Recovery Log|Full restore complete|restore complete|Recovery of Online|Completed: ALTER|"
    r"ALTER DATABASE|alter database|ALTER PLUGGABLE|alter pluggable|Starting ORACLE instance|Instance shutdown|"
    r"Shutting down|ORA-\d+|Archived Log entry|advanced to log sequence|RESETLOGS|Database mounted|"
    r"Opened|opened|closed|Recovery complete|Media Recovery Complete|Datafile \d+ (added|offline|online))"
)

NOISE = re.compile(r"(DBMS_QOPATCH|ORA-06512|ORA-20013|patch information)")

_lock = threading.Lock()
_cache: dict[str, tuple[float, object]] = {}
_proc: subprocess.Popen | None = None
_proc_scenario: str | None = None


def _cached(key: str, ttl: float, fn):
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1]
    value = fn()
    with _lock:
        _cache[key] = (now, value)
    return value


def _sh(args: list[str], timeout: float = 4) -> str:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout).stdout
    except (subprocess.TimeoutExpired, OSError):
        return ""


def _container(name: str) -> dict:
    out = _sh(["docker", "inspect", "-f", "{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}|{{.State.StartedAt}}", name]).strip()
    if not out:
        return {"state": "absent", "health": "", "started_at": None}
    state, health, started = (out.split("|") + ["", ""])[:3]
    return {"state": state, "health": health, "started_at": started}


def _open_mode(port: int) -> str | None:
    try:
        with oracledb.connect(user=settings.resilience_monitor_user, password=settings.resilience_monitor_password,
                              dsn=f"localhost:{port}/{settings.oracle_pdb_name}", tcp_connect_timeout=2) as c:
            cur = c.cursor()
            cur.execute("select open_mode from v$database")
            return cur.fetchone()[0]
    except Exception:
        return None


def _server(container: str, port: int, on_demand: bool = False) -> dict:
    info = _cached(f"c:{container}", 1.5, lambda: _container(container))
    mode = _cached(f"db:{port}", 3, lambda: _open_mode(port)) if info["state"] == "running" else None
    if info["state"] != "running":
        status = "STANDBY" if on_demand else ("DOWN" if info["state"] != "absent" else "OFF")
    elif mode:
        status = "OPEN"
    else:
        status = "STARTING"
    return {"container": container, "port": port, "status": status, "open_mode": mode, **info}


# Messages that are expected on a freshly restored database: shown once, explained, not as errors
BENIGN = [
    (re.compile(r"temp\d*\.dbf|ORA-01157|ORA-01186|ORA-27037|File \d+ not verified"),
     "info: temporary files are re-created automatically after RESETLOGS (expected on a restored database)"),
    (re.compile(r"Autobackup of control file failed|ORA-19504|ORA-27040|ORA-19624|/backups/primary"),
     "info: control file autobackup skipped: the recovery server sees the backups READ-ONLY (by design)"),
]


def _alert_raw(container: str) -> list[tuple[str, str]]:
    """(ISO timestamp, line) for the interesting lines of the alert log tail."""
    raw = _sh(["docker", "exec", container, "tail", "-n", "600", ALERT_LOG])
    out, stamp = [], ""
    for line in raw.splitlines():
        line = line.strip()
        if re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", line):
            stamp = line[:19]
            continue
        if line and stamp:
            out.append((stamp, line))
    return out


def _alert_log(raw: list[tuple[str, str]]) -> list[str]:
    lines, seen = [], set()
    for stamp, line in raw:
        if not ALERT_PATTERNS.search(line) or NOISE.search(line):
            continue
        for rx, note in BENIGN:
            if rx.search(line):
                line = note
                break
        if line.startswith("info:"):
            if line in seen:
                continue
            seen.add(line)
        line = re.sub(r"\s+LOS:0x.*$", "", line)  # archived log entries: keep the readable part
        lines.append(f"{stamp[11:19]}  {line[:150]}")
    return lines[-14:]


def _media_recovery(raw: list[tuple[str, str]], since: str | None) -> int | None:
    seq = None
    for stamp, line in raw:
        if since and stamp < since[:19]:
            continue
        m = re.search(r"Media Recovery Log \S*?(?:arch\d+_|_1_)(\d+)_", line)
        if m:
            seq = int(m.group(1))
    return seq


def _jsonl(path: Path, last: int) -> list[dict]:
    if not path.exists():
        return []
    out = []
    with open(path, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - 200_000))
        chunk = f.read().decode(errors="replace").splitlines()
    for line in chunk[-last:]:
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def _ts(s: str | None) -> float | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _latest_run() -> Path | None:
    runs = [p for d in (DR_DIR, INC_DIR) if d.exists() for p in d.iterdir() if (p / "live.jsonl").exists()]
    return max(runs, key=lambda p: (p / "live.jsonl").stat().st_mtime) if runs else None


def _traffic(run_dir: Path | None, t_end: float) -> dict:
    ledger = next(run_dir.glob("ledger_*.jsonl"), None) if run_dir else PORTAL_LEDGER
    times = []
    if ledger:
        for rec in _jsonl(ledger, 5000):
            t = _ts(rec.get("committed_at"))
            if t:
                times.append(t)
    now = t_end
    buckets = [0] * 60  # 60 x 2 s = the last two minutes
    for t in times:
        i = int((now - t) // 2)
        if 0 <= i < 60:
            buckets[59 - i] += 1
    recent = sum(1 for t in times if now - t <= 10)
    return {"commits": len(times), "last_commit_at": times[-1] if times else None,
            "per_minute": round(recent * 6, 1), "buckets": buckets}


def _run_state() -> dict | None:
    run_dir = _latest_run()
    if not run_dir:
        return None
    events = _jsonl(run_dir / "live.jsonl", 500)
    start = next((e for e in events if e.get("event") == "start"), {})
    end = next((e for e in events if e.get("event") == "end"), None)
    logs = [e for e in events if e.get("event") == "log"]
    kind = start.get("kind")
    sc = kind or (start.get("scenario") or run_dir.name)[0]
    stage_defs = STAGES.get(sc, [])
    stages, active_found = [], False
    for key, label, needle in stage_defs:
        hit = next((e for e in logs if needle in e.get("msg", "")), None)
        if hit:
            state = "done"
        elif not end and not active_found:
            state, active_found = "active", True
        else:
            state = "failed" if end and not end.get("verified") else "pending"
        stages.append({"key": key, "label": label, "state": state, "at": hit["t"] if hit else None})
    detected = next((e for e in logs if e.get("msg", "").startswith("DETECTED")), None)
    incident = next((e for e in logs if e.get("msg", "").startswith("INCIDENT")), None)
    open_ev = next((e for e in logs if any(k in e.get("msg", "") for k in ("back ONLINE", "PDB open RESETLOGS", "database rebuilt and OPEN", "reachable again"))), None)
    waiting = next((e for e in logs if e.get("msg", "").startswith("WAITING for a human decision")), None)
    approved = next((e for e in logs if e.get("msg", "").startswith("APPROVED")), None)
    t_now = time.time()
    t_det = _ts(detected["t"]) if detected else None
    if end and end.get("rto_seconds") is not None:
        rto, rto_running = end["rto_seconds"], False
    elif open_ev and t_det:
        rto, rto_running = round(_ts(open_ev["t"]) - t_det, 1), False
    elif t_det:
        rto, rto_running = round(t_now - t_det, 1), True
    else:
        rto, rto_running = None, False
    until_seq = None
    for e in logs:
        m = re.search(r"UNTIL SEQUENCE (\d+)", e.get("msg", ""))
        if m:
            until_seq = int(m.group(1))
    last_t = _ts(events[-1]["t"]) if events else t_now
    stale = not end and t_now - last_t > 900
    phase = ("restored" if end and end.get("verified") else "failed" if end or stale else
             "awaiting_approval" if waiting and not approved else
             "recovering" if detected else "incident" if incident else "preparing")
    return {
        "run_id": run_dir.name, "scenario": sc, "real_incident": bool(kind), "incident_id": start.get("incident_id"),
        "scenario_name": KIND_NAMES.get(sc) or SCENARIOS.get(sc, {}).get("name", sc),
        "approval": ({"pending": not approved and not end, "plan": waiting.get("plan"), "target_scn": waiting.get("target_scn"),
                      "asked_at": waiting["t"], "approved": approved["msg"] if approved else None} if waiting else None),
        "phase": phase, "started_at": start.get("t"), "finished": bool(end), "result": end,
        "stages": stages, "events": [{"t": e["t"], "msg": e["msg"]} for e in logs][-40:],
        "rto_seconds": rto, "rto_running": rto_running, "rto_target_seconds": 900, "rpo_target_seconds": 300,
        "incident_at": incident["t"] if incident else None, "until_sequence": until_seq,
        "traffic": _traffic(None if kind else run_dir, t_now if (kind or not end) else (_ts(end["t"]) or t_now)),
    }


def _backups() -> dict:
    jobs = _jsonl(JOBS, 50)
    last = jobs[-1] if jobs else None
    manifest = Path(settings.secondary_manifest_path)
    pieces = verified = 0
    if manifest.exists():
        try:
            data = json.loads(manifest.read_text())
            pieces = len(data)
            verified = sum(1 for v in data.values() if v.get("verified"))
        except ValueError:
            pass
    return {"last_job": last, "copy_pieces": pieces, "copy_verified": verified}


def _whatsapp_status() -> str:
    url = OPENWA_HEALTH
    try:
        import urllib.request
        with urllib.request.urlopen(url, timeout=1.5) as r:
            return "online" if r.status == 200 else "offline"
    except Exception:
        return "offline"


def _portal() -> dict:
    import urllib.request
    import urllib.error
    t0 = time.time()
    try:
        with urllib.request.urlopen(PORTAL_HEALTH, timeout=2.5) as r:
            body = json.loads(r.read() or b"{}")
            return {"status": "UP", "ms": body.get("ms"), "detail": None}
    except urllib.error.HTTPError as err:
        try:
            detail = json.loads(err.read() or b"{}").get("detail")
        except ValueError:
            detail = None
        return {"status": "DOWN", "ms": round((time.time() - t0) * 1000), "detail": detail}
    except Exception:
        return {"status": "OFF", "ms": None, "detail": "portal not running"}


def _watchdog() -> dict:
    try:
        w = json.loads(WATCHDOG_STATE.read_text())
    except (OSError, ValueError):
        return {"status": "OFF", "age": None}
    age = time.time() - (_ts(w.get("last_check")) or 0)
    if w.get("status") == "stopped" or (age > 30 and w.get("status") != "incident"):
        w["status"] = "OFF"
    w["age"] = round(age, 1)
    return w


def _busy() -> bool:
    return _proc is not None and _proc.poll() is None


@router.get("/state")
def live_state() -> dict:
    primary = _server(settings.oracle_container_name, settings.oracle_host_port)
    recovery = _server(RECOVERY_CONTAINER, RECOVERY_PORT, on_demand=True)
    run = _run_state()
    active = recovery if (recovery["state"] == "running" and (primary["state"] != "running"
                          or (run and run["scenario"] == "A" and not run["finished"]))) else primary
    raw = _cached(f"alert:{active['container']}", 2, lambda: _alert_raw(active["container"])) if active["state"] == "running" else []
    alert = _alert_log(raw)
    if run:
        run["media_recovery_seq"] = (_media_recovery(raw, (run["started_at"] or "").replace("+00:00", ""))
                                     if run["scenario"] == "A" and active["container"] == RECOVERY_CONTAINER else None)
    wa = _jsonl(WHATSAPP, 12)
    return {
        "now": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "servers": {"primary": primary, "recovery": recovery},
        "alert_log": {"container": active["container"], "lines": alert},
        "run": run,
        "busy": _busy() or bool(run and run["phase"] in ("preparing", "incident", "recovering")),
        "launching": _proc_scenario if _busy() else None,
        "whatsapp": {"gateway": _cached("wa", 5, _whatsapp_status), "messages": wa[-8:]},
        "alerts": _jsonl(ALERTS, 8),
        "backups": _cached("backups", 5, _backups),
        "scenarios": SCENARIOS,
        "portal": {**_cached("portal", 1.5, _portal), "traffic": _traffic(None, time.time())},
        "watchdog": _watchdog(),
    }


class Confirm(BaseModel):
    confirm: str


@router.post("/scenarios/{scenario}/run")
def run_scenario(scenario: str, body: Confirm) -> dict:
    global _proc, _proc_scenario
    if scenario not in SCENARIOS:
        raise HTTPException(404, "Unknown scenario")
    if body.confirm.strip().upper() != SCENARIOS[scenario]["confirm"]:
        raise HTTPException(400, f"Type {SCENARIOS[scenario]['confirm']} to confirm")
    if _busy():
        raise HTTPException(409, "A drill is already running")
    if _server(settings.oracle_container_name, settings.oracle_host_port)["status"] != "OPEN":
        raise HTTPException(409, "Production must be OPEN before a drill (use Fail back first)")
    log = DR_DIR / f"console_{scenario}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.log"
    DR_DIR.mkdir(parents=True, exist_ok=True)
    _proc = subprocess.Popen([str(RUN_SCENARIO), scenario], cwd=str(REPO_ROOT), stdout=open(log, "w"),
                             stderr=subprocess.STDOUT, start_new_session=True)
    _proc_scenario = scenario
    return {"started": scenario, "log": str(log.relative_to(REPO_ROOT))}


@router.post("/primary/start")
def start_primary(body: Confirm) -> dict:
    if body.confirm.strip().upper() != "FAIL BACK":
        raise HTTPException(400, "Type FAIL BACK to confirm")
    if _busy():
        raise HTTPException(409, "A drill is running")
    r = subprocess.run(["docker", "compose", "up", "-d", "db-primary"], cwd=str(REPO_ROOT),
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise HTTPException(500, "docker compose up failed")
    # the recovery server goes back to standby (frees ~3 GB on a laptop)
    subprocess.run(["docker", "compose", "--profile", "recovery", "stop", "db-recovery"], cwd=str(REPO_ROOT),
                   capture_output=True, text=True, timeout=180)
    with _lock:
        _cache.clear()
    return {"started": "db-primary"}


@router.post("/incidents/{run_id}/approve")
def approve_incident(run_id: str, body: Confirm, user: str = Depends(require_auth)) -> dict:
    """Human decision for an incident the watchdog will not fix alone (mass DELETE -> PITR)."""
    if body.confirm.strip().upper() != "APPROVE":
        raise HTTPException(400, "Type APPROVE to confirm")
    if not re.fullmatch(r"INC-\d{8}-\d{6}_[a-z_]+", run_id):
        raise HTTPException(404, "Unknown incident")
    d = INC_DIR / run_id
    if not (d / "live.jsonl").exists():
        raise HTTPException(404, "Unknown incident")
    events = _jsonl(d / "live.jsonl", 500)
    if any(e.get("event") == "end" for e in events) or any(e.get("msg", "").startswith("APPROVED") for e in events):
        raise HTTPException(409, "Already decided")
    if not any(e.get("msg", "").startswith("WAITING for a human decision") for e in events):
        raise HTTPException(409, "This incident does not need an approval")
    (d / "approval.json").write_text(json.dumps({"by": f"the ops platform (user {user})",
                                                 "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}))
    return {"approved": run_id}
