#!/usr/bin/env python3
"""Atlas Assurance — simulated customers using the portal (business traffic that never stops).

Behaves like real people on the website: sign in with a client code, pay a
monthly premium (most of the time) or file a claim. It only talks HTTP to the
portal, exactly like a browser; it never touches the database directly. When
the portal answers "service unavailable", the customer gives up and comes back
later, as a real customer would.

Usage: python3 atlas/customers.py [--portal http://localhost:8080] [--every 1.5]
"""
import argparse
import json
import random
import time
import urllib.error
import urllib.request
from datetime import datetime

CLAIMS = ["Rear-end collision at a roundabout", "Water leak in the kitchen", "Broken windscreen on the motorway",
          "Hospital stay after a fall", "Lost luggage at Casablanca airport", "Storm damage to the roof",
          "Pharmacy expenses after surgery", "Scratched car door in a parking lot"]


def call(base, path, body=None, token=None):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **({"X-Atlas-Session": token} if token else {})},
                                 method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as err:
        return err.code, {}
    except Exception:
        return 0, {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--portal", default="http://localhost:8080")
    ap.add_argument("--every", type=float, default=1.5)
    a = ap.parse_args()
    accounts, ok, unavailable = [], 0, 0
    print(f"[customers] simulated customers on {a.portal}, one action every ~{a.every}s", flush=True)
    while True:
        try:
            if not accounts:
                code, body = call(a.portal, "/api/demo-accounts?n=200")
                accounts = [x["client_code"] for x in body] if code == 200 else []
                if not accounts:
                    time.sleep(3)
                    continue
            client = random.choice(accounts)
            code, body = call(a.portal, "/api/login", {"client_code": client, "password": "atlas2026"})
            if code == 200:
                tok = body["token"]
                code, me = call(a.portal, "/api/me", token=tok)
                if code == 200 and me.get("policies"):
                    pol = random.choice(me["policies"])["id"]
                    r_ = random.random()
                    if r_ < 0.05:
                        kind = random.choice(["AUTO", "HOME", "HEALTH", "LIFE", "TRAVEL"])
                        code, r = call(a.portal, "/api/policies", {"type": kind, "params": {}}, tok)
                        what = f"subscribed {kind} policy {r.get('policy_number')}"
                    elif r_ < 0.8:
                        code, r = call(a.portal, "/api/pay", {"policy_id": pol}, tok)
                        what = f"paid {r.get('amount')} MAD ({r.get('reference')})"
                    else:
                        code, r = call(a.portal, "/api/claims", {"policy_id": pol, "description": random.choice(CLAIMS),
                                                                 "amount": random.randint(800, 25000)}, tok)
                        what = f"filed claim {r.get('claim_number')}"
            stamp = datetime.now().strftime("%H:%M:%S")
            if code == 200:
                ok += 1
                if ok % 10 == 0:
                    print(f"[customers] {stamp} {ok} transactions confirmed (last: {client} {what})", flush=True)
            elif code in (503, 0):
                unavailable += 1
                print(f"[customers] {stamp} {client}: portal says SERVICE UNAVAILABLE ({unavailable})", flush=True)
            time.sleep(random.uniform(0.5, 1.5) * a.every)
        except KeyboardInterrupt:
            return


if __name__ == "__main__":
    main()
