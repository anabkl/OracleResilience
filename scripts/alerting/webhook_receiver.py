#!/usr/bin/env python3
"""OracleResilience — local alert receiver (stands in for Slack / Teams / PagerDuty).

scripts/backup/notify.sh POSTs a JSON payload to NOTIFY_WEBHOOK_URL after
every backup job. In production that URL would be a Slack, Microsoft Teams
or on-call webhook. For a reproducible lab without external accounts, this
tiny receiver plays that role: it prints each alert in colour (so failures
are visible live during the demo) and appends it to
evidence/alerts/alerts.jsonl, which is the evidence that error
notifications were actually delivered.

It also receives the DR Lab incident lifecycle (INCIDENT -> RECOVERING ->
RECOVERED). When WhatsApp is configured (scripts/alerting/setup_whatsapp.sh),
those events and every FAILED/PARTIAL backup are forwarded to the manager's
phone through OpenWA, with a one-page incident report card on recovery.
Routine SUCCESS alerts stay here (no phone spam) unless WHATSAPP_NOTIFY_SUCCESS=1.

Listens on 127.0.0.1 (never exposed to the network). Run it with the project
venv so the report card can be drawn: .venv/bin/python3 scripts/alerting/webhook_receiver.py

Usage:
  python3 scripts/alerting/webhook_receiver.py [--port 9099]
"""
import argparse
import json
import os
import queue
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ALERT_LOG = os.path.join(ROOT, "evidence", "alerts", "alerts.jsonl")
COLOURS = {"SUCCESS": "\033[0;32m", "PARTIAL": "\033[0;33m", "FAILED": "\033[1;31m",
           "INCIDENT": "\033[1;31m", "RECOVERING": "\033[1;33m", "RECOVERED": "\033[1;32m", "RECOVERY_FAILED": "\033[1;31m"}
sys.path.insert(0, os.path.dirname(__file__))
import whatsapp  # noqa: E402

WA_LOG = os.path.join(ROOT, "evidence", "alerts", "whatsapp.jsonl")
NAMES = {"datafile_loss": "Atlas Assurance · Disk failure (datafile lost)",
         "mass_delete": "Atlas Assurance · Human error (mass DELETE)",
         "unreachable": "Atlas Assurance · Production unreachable",
         "B_datafile_loss": "Scenario B · Disk failure", "C_pitr_human_error": "Scenario C · Human error (mass DELETE)",
         "A_site_disaster": "Scenario A · Site disaster"}


# Alert grouping (as PagerDuty/Opsgenie do): while an incident is open, the scheduled backup
# jobs that fail *because* the database is down are logged but not pushed to the phone again.
OPEN_INCIDENT = {"scenario": None, "grouped": 0, "since": 0.0}  # auto-closes after 30 min


def whatsapp_messages(p: dict) -> list:
    """(kind, text, png) messages for one alert, or [] when it should not reach a phone."""
    st, sc = p.get("status"), p.get("scenario", "")
    name = NAMES.get(sc, sc)
    if OPEN_INCIDENT["scenario"] and time.time() - OPEN_INCIDENT["since"] > 1800:
        OPEN_INCIDENT.update(scenario=None, grouped=0)  # a run that never reported back must not mute alerts
    if st in ("FAILED", "PARTIAL") and OPEN_INCIDENT["scenario"]:
        OPEN_INCIDENT["grouped"] += 1
        print(f"   \033[0;35m↳ WhatsApp: grouped into the open incident ({p.get('job_type')})\033[0m", flush=True)
        return []
    if st == "INCIDENT":
        OPEN_INCIDENT.update(scenario=sc, grouped=0, since=time.time())
        head = f"🔴 *INCIDENT DETECTED*  ·  {p.get('incident_id') or 'OracleResilience'}\n{name}\n\n{p.get('message')}\n\n"
        if p.get("approval"):
            return [("text", head + "🟡 *Your decision is needed.*\nReply *OK* to approve the recovery,\n"
                                    "or approve it in the Ops platform.", None)]
        if p.get("manual"):
            return [("text", head + "The DBA team must decide (runbook: site disaster).", None)]
        return [("text", head + "Automatic recovery is starting. Next update in a few minutes.", None)]
    if st == "RECOVERING":
        return [("text", f"🟠 *RECOVERY IN PROGRESS*  ·  {name}\n{p.get('message')}", None)]
    if st in ("RECOVERED", "RECOVERY_FAILED"):
        r = p.get("result", {}); rp = r.get("rpo", {})
        ok = st == "RECOVERED"
        cap = (f"{'🟢 *SERVICE RESTORED*' if ok else '❌ *RECOVERY FAILED*'}  ·  {name}\n"
               f"Recovered in *{r.get('rto_seconds')} s* (target {r.get('rto_target_seconds')} s)\n"
               f"Data lost: *{rp.get('rpo_seconds')} s* (target {r.get('rpo_target_seconds')} s), "
               f"{rp.get('lost_commits')} {'customer transactions' if r.get('incident_id') else 'commits'} to re-enter (listed by the ledger)\n"
               f"Detected in {r.get('mttd_seconds')} s · verified by row counts + ledger\n"
               + (f"Approved by {r.get('approved_by')} after {r.get('decision_seconds')} s\n" if r.get('decision_seconds') is not None else "")
               + (f"{OPEN_INCIDENT['grouped']} backup alert(s) caused by the outage were grouped into this incident\n"
                  if OPEN_INCIDENT["grouped"] else "")
               + "Full report attached.")
        OPEN_INCIDENT.update(scenario=None, grouped=0)
        try:
            import report_card
            return [("image", cap, report_card.render(r))]
        except Exception:  # Pillow missing: still tell the manager
            return [("text", cap.replace("Full report attached.", f"Evidence: evidence/dr-lab/{r.get('run_id')}"), None)]
    if st in ("FAILED", "PARTIAL") or (st == "SUCCESS" and whatsapp._env().get("WHATSAPP_NOTIFY_SUCCESS") == "1"):
        icon = {"FAILED": "⚠️", "PARTIAL": "🟡", "SUCCESS": "✅"}[st]
        return [("text", f"{icon} *BACKUP {st}*  ·  job {p.get('job_type')}\n{p.get('message')}", None)]
    return []


OUTBOX = queue.Queue()  # one sender thread: the phone receives messages in the order they happened


def sender():
    while True:
        p = OUTBOX.get()
        try:
            forward(p)
        except Exception as err:  # never kill the alert window
            print(f"   \033[0;35m↳ WhatsApp error: {err}\033[0m", flush=True)


def forward(p: dict):
    for kind, text, png in whatsapp_messages(p):
        res = whatsapp.send_image(png, text) if kind == "image" else whatsapp.send_text(text)
        ok = all(200 <= code < 300 for code, _ in res) and res
        with open(WA_LOG, "a") as f:
            f.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "status": p.get("status"),
                                "job_type": p.get("job_type"), "kind": kind, "delivered": bool(ok), "text": text[:600],
                                "http": [code for code, _ in res]}) + "\n")
        print(f"   \033[0;35m↳ WhatsApp {kind}: {'sent' if ok else 'NOT sent ' + str(res)[:160]}\033[0m", flush=True)


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802 (http.server API)
        length = int(self.headers.get("Content-Length", 0))
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self.send_response(400)
            self.end_headers()
            return
        if not payload:  # empty body = reachability probe (tests), not an alert
            self.send_response(204)
            self.end_headers()
            return
        payload["received_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        os.makedirs(os.path.dirname(ALERT_LOG), exist_ok=True)
        with open(ALERT_LOG, "a") as f:
            f.write(json.dumps({k: v for k, v in payload.items() if k != "result"}) + "\n")
        status = payload.get("status", "?")
        colour = COLOURS.get(status, "")
        print(f"{colour}[ALERT {status}]\033[0m {payload['received_at']} "
              f"job={payload.get('job_type')} :: {payload.get('message')}", flush=True)
        if whatsapp.configured():
            OUTBOX.put(payload)
        self.send_response(204)
        self.end_headers()

    def log_message(self, *_):  # silence default access log
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9099)
    args = ap.parse_args()
    print(f"[alerts] listening on http://127.0.0.1:{args.port}/alert -> {ALERT_LOG}", flush=True)
    print(f"[alerts] WhatsApp forwarding: {'ON (incidents, recoveries, failed backups)' if whatsapp.configured() else 'off (scripts/alerting/setup_whatsapp.sh to enable)'}", flush=True)
    threading.Thread(target=sender, daemon=True).start()
    HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
