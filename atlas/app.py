"""Atlas Assurance — customer portal (the business application the DBA team protects).

A fictional Moroccan insurer. Customers sign in, see their policies, pay a
premium and file a claim. Every action is a real transaction in the Oracle PDB
(schema INSURANCE_APP), so when the database has a problem, customers feel it,
and when the DBA team recovers it, the portal comes back by itself.

Every transaction the portal CONFIRMS to a customer is also written to a ledger
outside the database (evidence/atlas/ledger.jsonl). After a recovery the
watchdog compares that ledger with the database: this is how the exact data
loss (RPO) is measured and how the list of customer work to re-enter is built.

Run (scripts/platform.sh does it):  backend/.venv/bin/uvicorn atlas.app:app --port 8080
Demo sign-in: any client code shown on the sign-in page, password atlas2026.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import random
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import oracledb
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).resolve().parent / "static"
LEDGER = ROOT / "evidence" / "atlas" / "ledger.jsonl"
DEMO_PASSWORD = "atlas2026"


def _env() -> dict:
    env = {}
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    env.update(os.environ)
    return env


ENV = _env()
APP = ENV.get("APP_SCHEMA_USER", "insurance_app")
DSN = f"localhost:{ENV.get('ORACLE_HOST_PORT', '1521')}/{ENV.get('ORACLE_PDB_NAME', 'FREEPDB1')}"
SECRET = (ENV.get("API_SECRET_KEY") or "atlas-demo").encode()
_ledger_lock = threading.Lock()

app = FastAPI(title="Atlas Assurance customer portal", docs_url=None, redoc_url=None)


class Unavailable(Exception):
    pass


@app.exception_handler(Unavailable)
def _unavailable(_req: Request, exc: Unavailable):
    return JSONResponse({"error": "service_unavailable", "detail": str(exc)}, status_code=503)


def db() -> oracledb.Connection:
    try:
        return oracledb.connect(user=APP, password=ENV["APP_SCHEMA_PASSWORD"], dsn=DSN, tcp_connect_timeout=2)
    except oracledb.Error as err:
        raise Unavailable(str(err).splitlines()[0])


def run(fn):
    """Runs fn(cursor) in one transaction; any Oracle error = the service is unavailable for the customer."""
    conn = db()
    try:
        cur = conn.cursor()
        cur.call_timeout = 8000
        out = fn(cur)
        conn.commit()
        return out
    except oracledb.Error as err:
        raise Unavailable(str(err).splitlines()[0])
    finally:
        try:
            conn.close()
        except oracledb.Error:
            pass


def ledger(kind: str, ref: str, client: str, amount: float):
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    rec = {"kind": kind, "ref": ref, "client": client, "amount": amount,
           "committed_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds")}
    with _ledger_lock, open(LEDGER, "a") as f:
        f.write(json.dumps(rec) + "\n")


# ----------------------------------------------------------------- session token (signed cookie)
def _sign(client_id: int, code: str) -> str:
    raw = f"{client_id}:{code}:{int(time.time())}"
    mac = hmac.new(SECRET, raw.encode(), hashlib.sha256).hexdigest()[:32]
    return base64.urlsafe_b64encode(f"{raw}:{mac}".encode()).decode()


def _who(request: Request) -> tuple[int, str]:
    tok = request.cookies.get("atlas_session") or request.headers.get("X-Atlas-Session", "")
    try:
        cid, code, ts, mac = base64.urlsafe_b64decode(tok.encode()).decode().split(":")
    except Exception:
        raise HTTPException(401, "Please sign in")
    good = hmac.new(SECRET, f"{cid}:{code}:{ts}".encode(), hashlib.sha256).hexdigest()[:32]
    if not hmac.compare_digest(good, mac) or time.time() - int(ts) > 8 * 3600:
        raise HTTPException(401, "Please sign in")
    return int(cid), code


# ----------------------------------------------------------------- API
class Login(BaseModel):
    client_code: str = Field(min_length=3, max_length=30)
    password: str = Field(max_length=100)


class Pay(BaseModel):
    policy_id: int


class Claim(BaseModel):
    policy_id: int
    description: str = Field(min_length=3, max_length=400)
    amount: float = Field(gt=0, lt=1_000_000)


@app.get("/api/health")
def health():
    t0 = time.time()

    def q(cur):
        cur.execute(f"SELECT COUNT(*) FROM {APP}.policies WHERE ROWNUM = 1")
        cur.execute(f"SELECT MAX(payment_id) FROM {APP}.payments")  # touches the insurance data/index tablespaces
        return True
    try:
        run(q)
        return {"status": "up", "ms": round((time.time() - t0) * 1000)}
    except Unavailable as err:
        return JSONResponse({"status": "down", "detail": str(err)}, status_code=503)


@app.get("/api/demo-accounts")
def demo_accounts(n: int = 6):
    def q(cur):
        cur.execute(f"""SELECT c.client_code, c.full_name, c.city FROM {APP}.clients c
                        WHERE EXISTS (SELECT 1 FROM {APP}.policies p WHERE p.client_id = c.client_id AND p.status = 'ACTIVE')
                        AND ROWNUM <= 400""")
        return cur.fetchall()
    rows = run(q)
    random.shuffle(rows)
    return [{"client_code": a, "name": b, "city": c} for a, b, c in rows[:max(1, min(n, 400))]]


@app.post("/api/login")
def login(body: Login, response: Response):
    if body.password != DEMO_PASSWORD:
        raise HTTPException(401, "Wrong client code or password")

    def q(cur):
        cur.execute(f"SELECT client_id, full_name FROM {APP}.clients WHERE client_code = :1", [body.client_code.strip().upper()])
        return cur.fetchone()
    row = run(q)
    if not row:
        raise HTTPException(401, "Wrong client code or password")
    tok = _sign(row[0], body.client_code.strip().upper())
    response.set_cookie("atlas_session", tok, httponly=True, samesite="lax", max_age=8 * 3600)
    return {"name": row[1], "token": tok}


@app.post("/api/logout")
def logout(response: Response):
    response.delete_cookie("atlas_session")
    return {"ok": True}


@app.get("/api/me")
def me(request: Request):
    cid, code = _who(request)

    def q(cur):
        cur.execute(f"SELECT full_name, city, email, phone, address, TO_CHAR(date_of_birth,'YYYY-MM-DD') FROM {APP}.clients WHERE client_id = :1", [cid])
        name, city, email, phone, address, dob = cur.fetchone()
        cur.execute(f"""SELECT policy_id, policy_number, policy_type, premium_amount, status,
                               TO_CHAR(start_date,'YYYY-MM-DD'), TO_CHAR(end_date,'YYYY-MM-DD')
                          FROM {APP}.policies WHERE client_id = :1 AND status = 'ACTIVE' ORDER BY policy_id FETCH FIRST 6 ROWS ONLY""", [cid])
        pols = [{"id": r[0], "number": r[1], "type": r[2], "premium": float(r[3]), "status": r[4],
                 "start": r[5], "end": r[6]} for r in cur.fetchall()]
        ids = [p["id"] for p in pols] or [-1]
        binds = ",".join(f":{i + 1}" for i in range(len(ids)))
        cur.execute(f"""SELECT payment_reference, amount, payment_method, TO_CHAR(payment_date,'YYYY-MM-DD HH24:MI'), policy_id
                          FROM {APP}.payments WHERE policy_id IN ({binds}) AND payment_type = 'PREMIUM'
                         ORDER BY payment_id DESC FETCH FIRST 6 ROWS ONLY""", ids)
        pays = [{"ref": r[0], "amount": float(r[1]), "method": r[2], "date": r[3], "policy_id": r[4]} for r in cur.fetchall()]
        cur.execute(f"""SELECT claim_number, claim_amount, status, TO_CHAR(claim_date,'YYYY-MM-DD'), incident_description
                          FROM {APP}.claims WHERE policy_id IN ({binds}) ORDER BY claim_id DESC FETCH FIRST 5 ROWS ONLY""", ids)
        claims = [{"number": r[0], "amount": float(r[1]), "status": r[2], "date": r[3], "description": r[4]}
                  for r in cur.fetchall()]
        return {"client_code": code, "name": name, "city": city, "email": email, "phone": phone, "address": address,
                "date_of_birth": dob, "policies": pols,
                "payments": pays, "claims": claims}
    return run(q)


@app.post("/api/pay")
def pay(body: Pay, request: Request):
    cid, code = _who(request)
    ref = f"ATL-P-{uuid.uuid4().hex[:12].upper()}"

    def q(cur):
        cur.execute(f"SELECT premium_amount FROM {APP}.policies WHERE policy_id = :1 AND client_id = :2 AND status = 'ACTIVE'", [body.policy_id, cid])
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, "Policy not found")
        amount = round(float(row[0]) / 12, 2)
        cur.execute(f"""INSERT INTO {APP}.payments (payment_reference, payment_type, policy_id, amount, payment_method)
                        VALUES (:1, 'PREMIUM', :2, :3, 'CARD')""", [ref, body.policy_id, amount])
        return amount
    amount = run(q)
    ledger("payment", ref, code, amount)
    return {"reference": ref, "amount": amount, "status": "PAID"}


@app.post("/api/claims")
def claim(body: Claim, request: Request):
    cid, code = _who(request)
    num = f"ATL-C-{uuid.uuid4().hex[:10].upper()}"

    def q(cur):
        cur.execute(f"SELECT 1 FROM {APP}.policies WHERE policy_id = :1 AND client_id = :2", [body.policy_id, cid])
        if not cur.fetchone():
            raise HTTPException(404, "Policy not found")
        cur.execute(f"""INSERT INTO {APP}.claims (claim_number, policy_id, claim_date, incident_description, claim_amount, status)
                        VALUES (:1, :2, TRUNC(SYSDATE), :3, :4, 'SUBMITTED')""",
                    [num, body.policy_id, body.description[:400], round(body.amount, 2)])
    run(q)
    ledger("claim", num, code, round(body.amount, 2))
    return {"claim_number": num, "status": "SUBMITTED"}


@app.get("/api/stats")
def stats():
    """Confirmed customer transactions per 2 s bucket over the last 2 minutes (read from the ledger)."""
    buckets, now, last = [0] * 60, time.time(), None
    if LEDGER.exists():
        with open(LEDGER, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 60_000))
            lines = f.read().decode(errors="replace").splitlines()[1:]
        for line in lines:
            try:
                t = datetime.fromisoformat(json.loads(line)["committed_at"]).timestamp()
            except (ValueError, KeyError):
                continue
            last = t
            i = int((now - t) // 2)
            if 0 <= i < 60:
                buckets[59 - i] += 1
    return {"buckets": buckets, "last_at": last, "per_minute": sum(buckets[-5:]) * 6}


# ----------------------------------------------------------------- products, quotes, subscriptions
PRODUCTS = {
    "AUTO": {"name": "Car insurance", "fields": ["car_value", "driver_age", "years_licensed"],
             "cover": ["Third-party liability (mandatory in Morocco)", "Theft and fire", "Broken glass", "24/7 roadside assistance"]},
    "HOME": {"name": "Home insurance", "fields": ["area_m2", "home_type", "contents_value"],
             "cover": ["Fire, water damage and storms", "Theft and vandalism", "Civil liability of the family", "Emergency repairs"]},
    "HEALTH": {"name": "Health cover", "fields": ["age", "bmi", "smoker", "children"],
               "cover": ["Hospital stays and surgery", "Doctor visits and medicines", "Maternity", "Third-party payment at partner clinics"]},
    "LIFE": {"name": "Life insurance", "fields": ["age", "capital", "smoker"],
             "cover": ["Capital paid to your family", "Total and permanent disability", "Funeral costs", "Free beneficiary change"]},
    "TRAVEL": {"name": "Travel cover", "fields": ["days", "zone", "travellers"],
               "cover": ["Medical costs abroad", "Repatriation", "Lost luggage", "Trip cancellation"]},
}
LIMITS = {"AUTO": (2880, 6760), "HOME": (900, 4790), "HEALTH": (774, 44000), "LIFE": (465, 2590), "TRAVEL": (250, 900)}


class QuoteIn(BaseModel):
    type: str
    params: dict


def _num(p: dict, k: str, lo: float, hi: float, default: float) -> float:
    try:
        v = float(p.get(k, default))
    except (TypeError, ValueError):
        raise HTTPException(400, f"Invalid value for {k}")
    if not lo <= v <= hi:
        raise HTTPException(400, f"{k.replace('_', ' ')} must be between {lo:g} and {hi:g}")
    return v


def price(kind: str, p: dict) -> dict:
    """Annual premium in MAD, with the factors shown to the customer."""
    if kind not in PRODUCTS:
        raise HTTPException(404, "Unknown product")
    f = []
    if kind == "AUTO":
        v, age, lic = _num(p, "car_value", 30000, 1500000, 180000), _num(p, "driver_age", 18, 90, 35), _num(p, "years_licensed", 0, 70, 10)
        base = 1800 + 0.012 * v; f += [("Base + vehicle value", base)]
        if age < 25: f.append(("Young driver (+35 %)", base * 0.35))
        if lic >= 10: f.append(("10+ years licence (−10 %)", -base * 0.10))
    elif kind == "HOME":
        m2, ctn = _num(p, "area_m2", 20, 1000, 90), _num(p, "contents_value", 0, 3000000, 80000)
        base = 600 + 14 * m2 + 0.004 * ctn; f += [("Area + contents", base)]
        if p.get("home_type") == "villa": f.append(("Villa (+30 %)", base * 0.30))
    elif kind == "HEALTH":
        # same risk factors as the public Medical Cost dataset our portfolio is built on
        age, bmi, ch = _num(p, "age", 18, 80, 35), _num(p, "bmi", 15, 55, 26), _num(p, "children", 0, 6, 0)
        smoker = str(p.get("smoker", "no")) == "yes"
        f += [("Age", 90 * age), ("Body mass index", 120 * max(0, bmi - 18)), ("Children", 170 * ch)]
        if smoker: f.append(("Smoker (risk factor ×4 in the data)", 8300))
    elif kind == "LIFE":
        age, cap = _num(p, "age", 18, 70, 35), _num(p, "capital", 50000, 2000000, 300000)
        base = cap * 0.0012 * (1 + max(0, age - 30) * 0.035); f.append(("Capital × age factor", base))
        if str(p.get("smoker", "no")) == "yes": f.append(("Smoker (+80 %)", base * 0.8))
    else:
        d, tr = _num(p, "days", 1, 365, 10), _num(p, "travellers", 1, 8, 1)
        zone = {"africa": 18, "europe": 25, "world": 40}.get(p.get("zone", "europe"), 25)
        f.append((f"{int(d)} days × {int(tr)} traveller(s)", d * tr * zone))
    lo, hi = LIMITS[kind]
    total = round(min(hi, max(lo, sum(x for _, x in f))), 2)
    return {"type": kind, "name": PRODUCTS[kind]["name"], "premium_year": total, "premium_month": round(total / 12, 2),
            "factors": [{"label": a, "amount": round(b, 2)} for a, b in f], "min": lo, "max": hi}


@app.get("/api/products")
def products():
    return {k: {"name": v["name"], "cover": v["cover"], "fields": v["fields"], "from_month": round(LIMITS[k][0] / 12, 2)}
            for k, v in PRODUCTS.items()}


@app.post("/api/quote")
def quote(body: QuoteIn):
    return price(body.type.upper(), body.params)


@app.post("/api/policies")
def subscribe(body: QuoteIn, request: Request):
    """New policy + first monthly premium, in ONE transaction."""
    cid, code = _who(request)
    q = price(body.type.upper(), body.params)
    num = f"ATL-POL-{uuid.uuid4().hex[:8].upper()}"
    ref = f"ATL-P-{uuid.uuid4().hex[:12].upper()}"

    def tx(cur):
        pid = cur.var(int)
        cur.execute(f"""INSERT INTO {APP}.policies (policy_number, client_id, policy_type, start_date, end_date, premium_amount, status)
                        VALUES (:1, :2, :3, TRUNC(SYSDATE), ADD_MONTHS(TRUNC(SYSDATE), 12), :4, 'ACTIVE')
                        RETURNING policy_id INTO :5""", [num, cid, q["type"], q["premium_year"], pid])
        cur.execute(f"""INSERT INTO {APP}.payments (payment_reference, payment_type, policy_id, amount, payment_method)
                        VALUES (:1, 'PREMIUM', :2, :3, 'CARD')""", [ref, pid.getvalue()[0], q["premium_month"]])
        return pid.getvalue()[0]
    pid = run(tx)
    ledger("policy", num, code, q["premium_year"])
    ledger("payment", ref, code, q["premium_month"])
    return {"policy_id": pid, "policy_number": num, "first_payment": ref, **q}


@app.get("/api/policies/{policy_id}")
def policy(policy_id: int, request: Request, offset: int = 0):
    cid, code = _who(request)

    def q(cur):
        cur.execute(f"""SELECT p.policy_id, p.policy_number, p.policy_type, p.premium_amount, p.status,
                               TO_CHAR(p.start_date,'YYYY-MM-DD'), TO_CHAR(p.end_date,'YYYY-MM-DD'), c.full_name, c.client_code,
                               c.address, c.city, TO_CHAR(c.date_of_birth,'YYYY-MM-DD'), c.national_id_masked
                          FROM {APP}.policies p JOIN {APP}.clients c ON c.client_id = p.client_id
                         WHERE p.policy_id = :1 AND p.client_id = :2""", [policy_id, cid])
        r = cur.fetchone()
        if not r:
            raise HTTPException(404, "Policy not found")
        cur.execute(f"""SELECT payment_reference, amount, payment_method, TO_CHAR(payment_date,'YYYY-MM-DD HH24:MI')
                          FROM {APP}.payments WHERE policy_id = :1 ORDER BY payment_id DESC
                         OFFSET :2 ROWS FETCH NEXT 10 ROWS ONLY""", [policy_id, max(0, offset)])
        pays = [{"ref": a, "amount": float(b), "method": c, "date": d} for a, b, c, d in cur.fetchall()]
        cur.execute(f"SELECT COUNT(*), NVL(SUM(amount),0) FROM {APP}.payments WHERE policy_id = :1", [policy_id])
        n, tot = cur.fetchone()
        return {"id": r[0], "number": r[1], "type": r[2], "name": PRODUCTS.get(r[2], {}).get("name", r[2]),
                "cover": PRODUCTS.get(r[2], {}).get("cover", []), "premium": float(r[3]), "status": r[4], "start": r[5],
                "end": r[6], "holder": r[7], "client_code": r[8], "address": r[9], "city": r[10], "date_of_birth": r[11],
                "national_id": r[12], "payments": pays, "payments_total": int(n), "paid_total": float(tot)}
    return run(q)


class Confirm(BaseModel):
    confirm: bool = False


@app.post("/api/policies/{policy_id}/cancel")
def cancel(policy_id: int, body: Confirm, request: Request):
    cid, code = _who(request)
    if not body.confirm:
        raise HTTPException(400, "Please confirm the cancellation")

    def q(cur):
        cur.execute(f"UPDATE {APP}.policies SET status = 'CANCELLED' WHERE policy_id = :1 AND client_id = :2 AND status = 'ACTIVE'",
                    [policy_id, cid])
        if cur.rowcount != 1:
            raise HTTPException(409, "This policy is not active")
    run(q)
    return {"status": "CANCELLED"}


@app.get("/api/payments")
def payments(request: Request, offset: int = 0):
    cid, code = _who(request)

    def q(cur):
        cur.execute(f"""SELECT y.payment_reference, y.amount, y.payment_method, TO_CHAR(y.payment_date,'YYYY-MM-DD HH24:MI'),
                               p.policy_number, p.policy_type
                          FROM {APP}.payments y JOIN {APP}.policies p ON p.policy_id = y.policy_id
                         WHERE p.client_id = :1 ORDER BY y.payment_id DESC OFFSET :2 ROWS FETCH NEXT 15 ROWS ONLY""", [cid, max(0, offset)])
        rows = [{"ref": a, "amount": float(b), "method": c, "date": d, "policy": e, "type": f_} for a, b, c, d, e, f_ in cur.fetchall()]
        cur.execute(f"""SELECT COUNT(*) FROM {APP}.payments y JOIN {APP}.policies p ON p.policy_id = y.policy_id
                         WHERE p.client_id = :1""", [cid])
        return {"payments": rows, "total": int(cur.fetchone()[0]), "offset": offset}
    return run(q)


@app.get("/api/payments/{ref}")
def receipt(ref: str, request: Request):
    cid, code = _who(request)

    def q(cur):
        cur.execute(f"""SELECT y.payment_reference, y.amount, y.payment_method, TO_CHAR(y.payment_date,'YYYY-MM-DD HH24:MI:SS'),
                               y.payment_type, p.policy_number, p.policy_type, c.full_name, c.client_code, c.address, c.city
                          FROM {APP}.payments y
                          LEFT JOIN {APP}.claims k ON k.claim_id = y.claim_id
                          JOIN {APP}.policies p ON p.policy_id = NVL(y.policy_id, k.policy_id)
                          JOIN {APP}.clients c ON c.client_id = p.client_id
                         WHERE y.payment_reference = :1 AND c.client_id = :2""", [ref, cid])
        r = cur.fetchone()
        if not r:
            raise HTTPException(404, "Receipt not found")
        return {"ref": r[0], "amount": float(r[1]), "method": r[2], "date": r[3], "kind": r[4], "policy": r[5],
                "type": r[6], "name": PRODUCTS.get(r[6], {}).get("name", r[6]), "holder": r[7], "client_code": r[8],
                "address": r[9], "city": r[10]}
    return run(q)


@app.get("/api/claims")
def claims(request: Request):
    cid, code = _who(request)

    def q(cur):
        cur.execute(f"""SELECT k.claim_number, k.claim_amount, k.status, TO_CHAR(k.claim_date,'YYYY-MM-DD'), k.incident_description,
                               p.policy_number, p.policy_type,
                               (SELECT MAX(y.payment_reference) FROM {APP}.payments y WHERE y.claim_id = k.claim_id)
                          FROM {APP}.claims k JOIN {APP}.policies p ON p.policy_id = k.policy_id
                         WHERE p.client_id = :1 ORDER BY k.claim_id DESC FETCH FIRST 50 ROWS ONLY""", [cid])
        return [{"number": a, "amount": float(b), "status": c, "date": d, "description": e, "policy": f_, "type": g,
                 "settlement": h} for a, b, c, d, e, f_, g, h in cur.fetchall()]
    return run(q)


@app.get("/api/claims/{number}")
def claim_detail(number: str, request: Request):
    cid, code = _who(request)

    def q(cur):
        cur.execute(f"""SELECT k.claim_id, k.claim_number, k.claim_amount, k.status, TO_CHAR(k.claim_date,'YYYY-MM-DD'),
                               k.incident_description, TO_CHAR(k.created_at,'YYYY-MM-DD HH24:MI'), TO_CHAR(k.updated_at,'YYYY-MM-DD HH24:MI'),
                               p.policy_number, p.policy_type
                          FROM {APP}.claims k JOIN {APP}.policies p ON p.policy_id = k.policy_id
                         WHERE k.claim_number = :1 AND p.client_id = :2""", [number, cid])
        r = cur.fetchone()
        if not r:
            raise HTTPException(404, "Claim not found")
        cur.execute(f"""SELECT payment_reference, amount, payment_method, TO_CHAR(payment_date,'YYYY-MM-DD HH24:MI')
                          FROM {APP}.payments WHERE claim_id = :1""", [r[0]])
        settle = [{"ref": a, "amount": float(b), "method": c, "date": d} for a, b, c, d in cur.fetchall()]
        order = ["SUBMITTED", "UNDER_REVIEW", "APPROVED", "PAID"]
        st = r[3]
        reached = order.index(st) if st in order else 1
        steps = [{"status": s, "done": i <= reached and st != "REJECTED" or (st == "REJECTED" and i <= 1)} for i, s in enumerate(order)]
        if st == "REJECTED":
            steps = steps[:2] + [{"status": "REJECTED", "done": True}]
        return {"number": r[1], "amount": float(r[2]), "status": st, "date": r[4], "description": r[5], "filed_at": r[6],
                "updated_at": r[7], "policy": r[8], "type": r[9], "steps": steps, "settlements": settle,
                "settlement_missing": st == "PAID" and not settle}
    return run(q)


class Profile(BaseModel):
    email: str = Field(max_length=120)
    phone: str = Field(max_length=30)
    address: str = Field(max_length=200)
    city: str = Field(min_length=2, max_length=80)


@app.put("/api/profile")
def profile(body: Profile, request: Request):
    cid, code = _who(request)
    if body.email and ("@" not in body.email or "." not in body.email.split("@")[-1]):
        raise HTTPException(400, "Please enter a valid e-mail address")

    def q(cur):
        cur.execute(f"UPDATE {APP}.clients SET email = :1, phone = :2, address = :3, city = :4 WHERE client_id = :5",
                    [body.email.strip() or None, body.phone.strip() or None, body.address.strip() or None, body.city.strip(), cid])
    run(q)
    return {"saved": True}


# ----------------------------------------------------------------- support tickets (own table, created on first start)
TICKETS_DDL = f"""CREATE TABLE IF NOT EXISTS {APP}.support_tickets (
  ticket_id     NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  ticket_number VARCHAR2(20)  NOT NULL UNIQUE,
  client_id     NUMBER        REFERENCES {APP}.clients (client_id),
  contact_name  VARCHAR2(120) NOT NULL,
  contact_email VARCHAR2(120) NOT NULL,
  subject       VARCHAR2(60)  NOT NULL,
  message       VARCHAR2(2000) NOT NULL,
  status        VARCHAR2(20)  DEFAULT 'OPEN' NOT NULL CHECK (status IN ('OPEN','ANSWERED','CLOSED')),
  created_at    TIMESTAMP(6)  DEFAULT SYSTIMESTAMP NOT NULL
) TABLESPACE TBS_INSURANCE_DATA"""


@app.on_event("startup")
def _tickets_table():
    try:
        run(lambda cur: cur.execute(TICKETS_DDL))
    except Exception:
        pass  # database down at start: retried on the first ticket


class Ticket(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=120)
    subject: str = Field(min_length=2, max_length=60)
    message: str = Field(min_length=5, max_length=2000)


@app.post("/api/contact")
def contact(body: Ticket, request: Request):
    try:
        cid, code = _who(request)
    except HTTPException:
        cid, code = None, "guest"
    if "@" not in body.email:
        raise HTTPException(400, "Please enter a valid e-mail address")
    num = f"TCK-{datetime.now().strftime('%y%m%d')}-{uuid.uuid4().hex[:5].upper()}"

    def q(cur):
        cur.execute(TICKETS_DDL)
        cur.execute(f"""INSERT INTO {APP}.support_tickets (ticket_number, client_id, contact_name, contact_email, subject, message)
                        VALUES (:1, :2, :3, :4, :5, :6)""", [num, cid, body.name, body.email, body.subject, body.message])
    run(q)
    ledger("ticket", num, code, 0)
    return {"ticket": num, "status": "OPEN"}


@app.get("/api/tickets")
def tickets(request: Request):
    cid, code = _who(request)

    def q(cur):
        cur.execute(TICKETS_DDL)
        cur.execute(f"""SELECT ticket_number, subject, status, TO_CHAR(created_at,'YYYY-MM-DD HH24:MI') FROM {APP}.support_tickets
                         WHERE client_id = :1 ORDER BY ticket_id DESC FETCH FIRST 10 ROWS ONLY""", [cid])
        return [{"ticket": a, "subject": b, "status": c, "date": d} for a, b, c, d in cur.fetchall()]
    return run(q)


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")
