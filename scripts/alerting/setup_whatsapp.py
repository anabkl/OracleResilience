#!/usr/bin/env python3
"""OracleResilience — one-time WhatsApp on-call setup (OpenWA gateway).

Usage:  scripts/alerting/setup_whatsapp.sh <manager_number> [<number2> ...] [--pair <bot_number>]
        numbers = digits with country code, no '+' (e.g. 2126XXXXXXXX)

What it does:
  1. starts the OpenWA container (compose profile "whatsapp") and waits for /api/health
  2. reads the admin API key that OpenWA generated on first boot
  3. creates (or reuses) the session "oracleresilience" and starts it
  4. saves the QR code as whatsapp_qr.png (Windows Downloads folder when run in WSL)
     -> scan it with the BOT phone: WhatsApp > Linked devices > Link a device
  5. waits until the session is "ready"
  6. writes OPENWA_URL / OPENWA_API_KEY / OPENWA_SESSION_ID / WHATSAPP_TO into .env
  7. sends a test message to every recipient
Standard library only.
"""
import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CONTAINER = "oracleresilience-openwa"
SESSION_NAME = "oracleresilience"


def env_value(key, default=""):
    if os.environ.get(key):
        return os.environ[key]
    path = os.path.join(ROOT, ".env")
    if os.path.exists(path):
        for line in open(path):
            if line.startswith(key + "="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return default


PORT = env_value("OPENWA_HOST_PORT", "2785")
BASE = env_value("OPENWA_URL", f"http://localhost:{PORT}/api").rstrip("/")


def say(msg):
    print(f"\033[1;36m[whatsapp-setup]\033[0m {msg}", flush=True)


def die(msg):
    print(f"\033[1;31m[whatsapp-setup] ERROR:\033[0m {msg}", flush=True)
    sys.exit(1)


def call(method, route, key=None, body=None, timeout=30):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if key:
        headers["X-API-Key"] = key
    req = urllib.request.Request(BASE + route, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            txt = r.read().decode(errors="replace")
            return r.status, (json.loads(txt) if txt.strip() else {})
    except urllib.error.HTTPError as err:
        txt = err.read().decode(errors="replace")
        try:
            return err.code, json.loads(txt)
        except ValueError:
            return err.code, {"raw": txt[:300]}
    except Exception as err:
        return 0, {"error": str(err)}


def unwrap(obj):
    """OpenWA may wrap payloads as {"data": ...}; accept both shapes."""
    if isinstance(obj, dict) and "data" in obj and len(obj) <= 3:
        return obj["data"]
    return obj


def start_container():
    say("Starting the OpenWA gateway container (first time: image download, ~1-3 min)...")
    r = subprocess.run(["docker", "compose", "--profile", "whatsapp", "up", "-d", "openwa"], cwd=ROOT)
    if r.returncode != 0:
        die("docker compose could not start the openwa service")
    for i in range(90):
        code, _ = call("GET", "/health")
        if code == 200:
            say("Gateway is up.")
            return
        time.sleep(2)
    die(f"gateway not healthy after 3 min. Check: docker logs {CONTAINER}")


def read_api_key():
    key = env_value("OPENWA_API_KEY")
    if key:
        code, _ = call("GET", "/sessions", key)
        if code == 200:
            return key
    for _ in range(30):
        r = subprocess.run(["docker", "exec", CONTAINER, "cat", "/app/data/.api-key"],
                           capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
        time.sleep(2)
    die(f"could not read the API key. Look for it in: docker logs {CONTAINER}")


def find_or_create_session(key):
    code, body = call("GET", "/sessions", key)
    if code != 200:
        die(f"GET /sessions failed ({code}): {body}")
    for s in unwrap(body) or []:
        if s.get("name") == SESSION_NAME:
            say(f"Reusing session '{SESSION_NAME}' ({s.get('status')}).")
            return s["id"], s.get("status")
    code, body = call("POST", "/sessions", key, {"name": SESSION_NAME})
    if code not in (200, 201):
        die(f"POST /sessions failed ({code}): {body}")
    s = unwrap(body)
    say(f"Created session '{SESSION_NAME}'.")
    return s["id"], s.get("status", "created")


def status_of(key, sid):
    code, body = call("GET", f"/sessions/{sid}", key)
    return unwrap(body).get("status") if code == 200 else None


def qr_target():
    """Windows Downloads folder when running in WSL, else the repository root."""
    try:
        prof = subprocess.run(["cmd.exe", "/c", "echo %USERPROFILE%"], capture_output=True,
                              text=True, timeout=10, cwd="/mnt/c").stdout.strip()
        if prof and "%" not in prof:
            win = subprocess.run(["wslpath", "-u", prof], capture_output=True, text=True).stdout.strip()
            if win and os.path.isdir(os.path.join(win, "Downloads")):
                return os.path.join(win, "Downloads", "whatsapp_qr.png"), True
    except Exception:
        pass
    return os.path.join(ROOT, "whatsapp_qr.png"), False


def open_file(path, windows):
    try:
        if windows:
            win = subprocess.run(["wslpath", "-w", path], capture_output=True, text=True).stdout.strip()
            subprocess.Popen(["explorer.exe", win], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def pair_with_code(key, sid, bot):
    """Alternative to the QR: WhatsApp > Linked devices > Link a device > 'Link with phone number instead'."""
    for _ in range(60):
        if status_of(key, sid) == "qr_ready":
            break
        time.sleep(3)
    code, body = call("POST", f"/sessions/{sid}/pairing-code", key, {"phoneNumber": bot})
    pc = unwrap(body).get("pairingCode") if code in (200, 201) else None
    if not pc:
        die(f"pairing code refused ({code}): {body}")
    say("On the BOT phone: WhatsApp > Linked devices > Link a device > 'Link with phone number instead',")
    say(f"then type this code:   \033[1;33m{pc[:4]}-{pc[4:]}\033[0m")


def link_phone(key, sid, status, bot=None):
    if status == "ready":
        say("Session already linked to a phone.")
        return
    if status in (None, "created", "disconnected", "failed", "action_required"):
        call("POST", f"/sessions/{sid}/start", key, {})
    if bot:
        pair_with_code(key, sid, bot)
    base_path, windows = qr_target()
    last_qr, opened = None, False
    deadline = time.time() + 300
    while time.time() < deadline:
        st = status_of(key, sid)
        if st == "ready":
            print()
            say("\033[1;32mPhone linked. Session is READY.\033[0m")
            return
        if st == "qr_ready":
            code, body = call("GET", f"/sessions/{sid}/qr", key)
            qr = unwrap(body).get("qrCode", "") if code == 200 else ""
            if qr and qr != last_qr and not bot:
                try:  # Windows Photos locks the open file: write a new name each time
                    path = base_path.replace(".png", time.strftime("_%H%M%S.png"))
                    with open(path, "wb") as f:
                        f.write(base64.b64decode(qr.split(",", 1)[-1]))
                except OSError as err:
                    print(f"\r  could not save the QR ({err}); use --pair <bot number> instead", flush=True)
                    last_qr = qr
                    continue
                last_qr = qr
                if not opened:
                    say(f"QR code saved: {path}")
                    say("On the BOT phone (spare SIM): WhatsApp > Settings > Linked devices > Link a device,")
                    say("then scan the QR image. It changes every ~20 s: each NEW one opens by itself,")
                    say("always scan the window that opened LAST (close the old ones).")
                    opened = True
                else:
                    print(f"\r  NEW QR code at {time.strftime('%H:%M:%S')}, opened again        ", flush=True)
                open_file(path, windows)
        elif st in ("failed",):
            die(f"session failed. Check: docker logs {CONTAINER}")
        print(f"\r  status: {st or '...':<16}", end="", flush=True)
        time.sleep(3)
    print()
    die("not linked within 5 minutes. Run the script again to get a fresh QR code.")


def write_env(values):
    path = os.path.join(ROOT, ".env")
    lines = open(path).read().splitlines() if os.path.exists(path) else []
    done = set()
    for i, line in enumerate(lines):
        k = line.split("=", 1)[0].strip()
        if k in values:
            lines[i] = f"{k}={values[k]}"
            done.add(k)
    if any(k not in done for k in values):
        lines += ["", "# WhatsApp on-call channel (written by scripts/alerting/setup_whatsapp.sh)"]
        lines += [f"{k}={v}" for k, v in values.items() if k not in done]
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(path, 0o600)
    say(".env updated (OPENWA_URL, OPENWA_API_KEY, OPENWA_SESSION_ID, WHATSAPP_TO).")


def main():
    args = sys.argv[1:]
    bot = None
    if "--pair" in args:  # --pair <bot number>: link with an 8-character code instead of the QR
        i = args.index("--pair")
        bot = args[i + 1].lstrip("+") if i + 1 < len(args) else ""
        del args[i:i + 2]
        if not (bot.isdigit() and 6 <= len(bot) <= 15):
            die("--pair needs the BOT phone number, digits with country code")
    numbers = [n.strip().lstrip("+").replace(" ", "") for n in args if n.strip()]
    if not numbers:
        numbers = [n for n in env_value("WHATSAPP_TO").split(",") if n]
    if not numbers or not all(n.isdigit() and len(n) >= 8 for n in numbers):
        die("give the manager's number with country code, digits only. Example: setup_whatsapp.sh 2126XXXXXXXX")
    start_container()
    key = read_api_key()
    sid, status = find_or_create_session(key)
    link_phone(key, sid, status, bot)
    write_env({"OPENWA_URL": BASE, "OPENWA_API_KEY": key, "OPENWA_SESSION_ID": sid,
               "WHATSAPP_TO": ",".join(numbers)})
    sys.path.insert(0, os.path.dirname(__file__))
    import whatsapp  # noqa: E402  (reads the .env we just wrote)
    results = whatsapp.send_text("✅ *OracleResilience on-call bot connected*\n"
                                 "You will receive incident, recovery and backup-failure alerts here.")
    for (code, body), n in zip(results, numbers):
        ok = 200 <= code < 300
        say(f"test message to {n[:4]}…{n[-2:]}: {'SENT' if ok else f'FAILED ({code}) {body}'}")
    if not all(200 <= c < 300 for c, _ in results):
        sys.exit(2)
    say("Done. Restart the alert window (webhook_receiver.py) so it picks up the new settings.")


if __name__ == "__main__":
    main()
