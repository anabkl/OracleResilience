#!/usr/bin/env python3
"""OracleResilience — WhatsApp delivery through a self-hosted OpenWA gateway.

Why: a backup alert that nobody reads is useless. Companies route incidents to
the on-call person's phone (PagerDuty, Opsgenie); we do the same with WhatsApp.
The alert window (webhook_receiver.py) stays the primary record and fallback:
WhatsApp is an extra channel and can never fail a job or a recovery.

Configuration (.env), written by scripts/alerting/setup_whatsapp.sh:
  OPENWA_URL         http://localhost:2785/api
  OPENWA_API_KEY     admin key printed by OpenWA on first boot
  OPENWA_SESSION_ID  id of the linked WhatsApp session (the bot's dedicated number)
  WHATSAPP_TO        recipients, digits with country code, comma separated (e.g. 2126XXXXXXXX)

Standard library only. Every call is best effort, with a short timeout.
"""
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _env() -> dict:
    env = {}
    path = os.path.join(ROOT, ".env")
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    env.update({k: v for k, v in os.environ.items() if k.startswith(("OPENWA_", "WHATSAPP_"))})
    return env


def configured() -> bool:
    e = _env()
    return all(e.get(k) for k in ("OPENWA_API_KEY", "OPENWA_SESSION_ID", "WHATSAPP_TO"))


def _post(route: str, body: dict, timeout: int = 30) -> tuple:
    e = _env()
    url = e.get("OPENWA_URL", "http://localhost:2785/api").rstrip("/") + route
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "X-API-Key": e["OPENWA_API_KEY"]})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode(errors="replace")[:300]
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode(errors="replace")[:300]
    except Exception as err:  # network down, gateway not started...
        return 0, str(err)


def _chats() -> list:
    return [n.strip().lstrip("+") + "@c.us" for n in _env().get("WHATSAPP_TO", "").split(",") if n.strip()]


def send_text(text: str) -> list:
    sid = _env().get("OPENWA_SESSION_ID")
    return [_post(f"/sessions/{sid}/messages/send-text", {"chatId": c, "text": text[:4000]}) for c in _chats()]


def send_image(png: bytes, caption: str, filename: str = "incident_report.png") -> list:
    sid = _env().get("OPENWA_SESSION_ID")
    b64 = base64.b64encode(png).decode()
    return [_post(f"/sessions/{sid}/messages/send-image", {"chatId": c, "base64": b64, "mimetype": "image/png",
                                                            "filename": filename, "caption": caption[:1000]}, timeout=60)
            for c in _chats()]


def _get(route: str, timeout: int = 10):
    e = _env()
    url = e.get("OPENWA_URL", "http://localhost:2785/api").rstrip("/") + route
    req = urllib.request.Request(url, headers={"X-API-Key": e.get("OPENWA_API_KEY", "")})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode(errors="replace") or "null")
    except Exception as err:
        return 0, str(err)


def call_link() -> str | None:
    """A WhatsApp audio call link for the incident bridge (the 'war room' call), or None."""
    import time
    sid = _env().get("OPENWA_SESSION_ID")
    code, body = _post(f"/sessions/{sid}/calls/link", {"type": "audio", "startTime": int(time.time() * 1000)})
    if 200 <= code < 300:
        try:
            return json.loads(body).get("link")
        except ValueError:
            return None
    return None


def replies_since(since_epoch: float) -> list:
    """Text messages the on-call recipients sent TO the bot after since_epoch: [(number, text, epoch)].
    Only the numbers in WHATSAPP_TO are read, so nobody else can approve anything."""
    sid = _env().get("OPENWA_SESSION_ID")
    out = []
    for chat in _chats():
        code, body = _get(f"/sessions/{sid}/messages/{chat}/history?limit=15")
        if code != 200 or not isinstance(body, list):
            code, body = _get(f"/sessions/{sid}/messages?chatId={chat}&direction=incoming&limit=15&inlineMedia=false")
            body = body.get("messages", []) if code == 200 and isinstance(body, dict) else []
            body = [dict(m, fromMe=False) for m in body]
        for m in body:
            ts = m.get("timestamp") or 0
            if not m.get("fromMe") and ts >= since_epoch and (m.get("body") or "").strip():
                out.append((chat.split("@")[0], m["body"].strip(), ts))
    return out


if __name__ == "__main__":  # manual test: python3 scripts/alerting/whatsapp.py "hello"
    import sys
    if not configured():
        sys.exit("WhatsApp not configured: run scripts/alerting/setup_whatsapp.sh")
    if sys.argv[1:2] == ["--replies"]:  # check that the bot can READ the manager's replies (approval by "OK")
        import time
        found = replies_since(time.time() - 3600)
        print("\n".join(f"+{n}  {t!r}  {time.strftime('%H:%M:%S', time.localtime(ts))}" for n, t, ts in found)
              or "no reply from the on-call number in the last hour (send 'test' to the bot from it, then retry)")
        sys.exit(0)
    print(send_text(" ".join(sys.argv[1:]) or "✅ OracleResilience: WhatsApp channel test"))
