#!/usr/bin/env python3
"""OracleResilience — realistic insurance dataset built from a PUBLIC dataset.

Why: a backup/recovery study only means something at a realistic volume and
with realistic distributions, but a real insurer's customer data can never be
used (Moroccan law 09-08 / CNDP, GDPR). So we take the public "Medical Cost
Personal" dataset (1,338 real, anonymous insured persons: age, sex, BMI,
children, smoker, region, yearly medical charges; see data/public/README.md)
as the *empirical distribution* of the portfolio, and scale it up:

  each client     = one real profile drawn from the 1,338 (age, sex, BMI,
                    smoker, children, region), with small jitter
  HEALTH premium  = the profile's real yearly charges, priced with a loading
                    factor and converted to MAD
  other policies  = AUTO / HOME / LIFE / TRAVEL with actuarial-style rules
                    (young drivers and smokers cost more, etc.)
  monthly premium payments since the policy start (up to 24 months)
  claims          = frequency driven by the real risk factors (smoker, BMI,
                    age); severity drawn around the profile's real charges

Names, IDs, e-mails and phones remain fictional (no personal data).
Default size: 50,000 clients -> ~95,000 policies, ~1.1 M payments,
~20,000 claims, plus one TRANSACTION_AUDIT row per business row.

Idempotent: a table that already reaches its target is not touched.

Usage (via the wrapper, which loads .env): scripts/data/generate_synthetic_data.sh
  DATASET_PROFILE=realistic (default) | synthetic (small legacy generator)
  DATASET_SIZE_CLIENTS=50000
"""
import csv
import math
import os
import random
import sys
import time
from datetime import date, datetime, timedelta

import oracledb

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CSV = os.path.join(ROOT, "data", "public", "medical_cost_personal.csv")
BATCH = 20000
# US medical costs (USD) -> Moroccan cost level (MAD): purchasing-power style
# index, so the average HEALTH premium lands near 9,000 MAD/year.
COST_INDEX_MAD_PER_USD = 0.6

FIRST_M = ["Youssef", "Omar", "Yassine", "Karim", "Hamza", "Anas", "Reda", "Mehdi", "Ayoub", "Soufiane", "Amine", "Walid", "Hicham", "Rachid", "Adil", "Nabil", "Othmane", "Ilyas"]
FIRST_F = ["Imane", "Salma", "Nour", "Lina", "Sara", "Meryem", "Hiba", "Fatima", "Zineb", "Khadija", "Rania", "Dounia", "Asmae", "Ghita", "Houda", "Siham", "Kenza", "Yasmine"]
LAST = ["Benali", "El Fassi", "Tazi", "Chraibi", "Berrada", "Alaoui", "Idrissi", "Bennani", "Lahlou", "Saidi", "Mansouri", "Qadiri", "Zaki", "Haddou", "Bakkali", "Ouali", "Sabir", "Jamal", "Bouzid", "Cherkaoui", "Amrani", "Naciri", "Filali", "Kettani"]
# the dataset's 4 US regions mapped to 4 Moroccan regions (cities weighted by size)
REGIONS = {
    "northeast": ["Tangier", "Tetouan", "Al Hoceima", "Oujda", "Nador"],
    "northwest": ["Rabat", "Sale", "Kenitra", "Casablanca", "Casablanca", "Casablanca", "Mohammedia"],
    "southeast": ["Marrakech", "Marrakech", "Safi", "Ouarzazate", "Errachidia"],
    "southwest": ["Agadir", "Agadir", "Tiznit", "Taroudant", "Laayoune"],
}
METHODS, METHOD_W = ["BANK_TRANSFER", "CARD", "CHECK", "CASH"], [0.55, 0.30, 0.10, 0.05]
DESCR = {
    "HEALTH": ["Hospitalisation", "Specialist consultation and tests", "Surgery", "Maternity", "Chronic treatment"],
    "AUTO": ["Rear-end collision", "Windscreen broken", "Theft of vehicle", "Parking damage", "Third-party injury"],
    "HOME": ["Water damage", "Burglary", "Fire in kitchen", "Storm damage to roof"],
    "LIFE": ["Death benefit claim", "Disability benefit claim"],
    "TRAVEL": ["Medical emergency abroad", "Lost baggage", "Trip cancellation"],
}


def env(k, d=None):
    return os.environ.get(k, d)


def connect():
    return oracledb.connect(user=env("APP_SCHEMA_USER"), password=env("APP_SCHEMA_PASSWORD"),
                            dsn=f"localhost:{env('ORACLE_HOST_PORT', '1521')}/{env('ORACLE_PDB_NAME', 'FREEPDB1')}")


def load_profiles():
    with open(CSV, newline="") as f:
        return [{"age": int(r["age"]), "sex": r["sex"], "bmi": float(r["bmi"]), "children": int(r["children"]),
                 "smoker": r["smoker"] == "yes", "region": r["region"], "charges": float(r["charges"])} for r in csv.DictReader(f)]


def count(cur, t):
    cur.execute(f"SELECT COUNT(*) FROM {t}")  # fixed internal table names only
    return cur.fetchone()[0]


def scn(cur):
    cur.execute("SELECT DBMS_FLASHBACK.GET_SYSTEM_CHANGE_NUMBER() FROM dual")
    return cur.fetchone()[0]


def insert(conn, table, cols, rows, pk_col, audit_tag, run):
    """Batched insert + one audit row per business row (same transaction)."""
    cur = conn.cursor()
    ids = []
    binds = ", ".join(f":{i + 1}" for i in range(len(cols)))
    for s in range(0, len(rows), BATCH):
        chunk = rows[s:s + BATCH]
        c = scn(cur)
        id_var = cur.var(oracledb.NUMBER, arraysize=len(chunk))
        cur.setinputsizes(*([None] * len(cols)), id_var)
        cur.executemany(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({binds}) RETURNING {pk_col} INTO :{len(cols) + 1}", chunk)
        new = [int(v[0]) for v in id_var.values]
        cur.setinputsizes()
        cur.executemany("INSERT INTO TRANSACTION_AUDIT (transaction_uid, table_name, operation, record_pk, event_scn, notes) "
                        "VALUES (:1, :2, 'INSERT', :3, :4, :5)",
                        [(f"RLS-{run}-{audit_tag}-{i}", table, str(i), c, "realistic dataset load") for i in new])
        conn.commit()
        ids += new
        print(f"[{table.lower()}] {len(ids):,}/{len(rows):,} rows", flush=True)
    return ids


def premium(ptype, p):
    """Yearly premium in MAD, actuarial-style rules on the real risk factors."""
    if ptype == "HEALTH":
        return p["charges"] * COST_INDEX_MAD_PER_USD * 1.15  # real expected cost + 15 % loading
    if ptype == "AUTO":
        return (5200 if p["age"] < 25 else 3600 if p["age"] < 60 else 4300) * random.uniform(0.8, 1.3)
    if ptype == "HOME":
        return random.uniform(900, 3200) * (1 + 0.1 * p["children"])
    if ptype == "LIFE":
        return (12 * p["age"] + 300) * (2.2 if p["smoker"] else 1.0) * random.uniform(0.9, 1.1)
    return random.uniform(250, 900)  # TRAVEL


def claim_rate(ptype, p):
    """Yearly claim probability, driven by the real profile."""
    r = {"HEALTH": 0.22, "AUTO": 0.12, "HOME": 0.06, "LIFE": 0.004, "TRAVEL": 0.08}[ptype]
    if ptype == "HEALTH":
        r *= (2.1 if p["smoker"] else 1.0) * (1.3 if p["bmi"] >= 30 else 1.0) * (1 + max(0, p["age"] - 40) / 60)
    if ptype == "AUTO" and p["age"] < 25:
        r *= 1.8
    return min(r, 0.95)


def severity(ptype, p):
    if ptype == "HEALTH":
        return p["charges"] * COST_INDEX_MAD_PER_USD * random.lognormvariate(-0.6, 0.6)
    base = {"AUTO": 9000, "HOME": 14000, "LIFE": 250000, "TRAVEL": 6000}[ptype]
    return base * random.lognormvariate(-0.3, 0.7)


def main():
    random.seed(int(env("DATASET_RANDOM_SEED", "42")))
    n_clients = int(env("DATASET_SIZE_CLIENTS", "50000"))
    run = f"{int(time.time()) % 1000000:06d}"
    profiles = load_profiles()
    print(f"[source] {len(profiles)} real insured profiles from {os.path.relpath(CSV, ROOT)}; scaling to {n_clients:,} clients")
    today = date.today()
    t0 = time.time()
    conn = connect()
    cur = conn.cursor()
    if count(cur, "CLIENTS") >= n_clients:
        print(f"[skip] CLIENTS already has >= {n_clients:,} rows: dataset in place, nothing to do.")
        return 0

    # ---------------------------------------------------------------- clients
    portfolio, rows = [], []
    for i in range(n_clients):
        p = dict(random.choice(profiles))
        p["age"] = max(18, min(80, p["age"] + random.randint(-2, 2)))
        p["bmi"] = round(p["bmi"] + random.uniform(-1, 1), 1)
        first = random.choice(FIRST_F if p["sex"] == "female" else FIRST_M)
        last = random.choice(LAST)
        dob = today - timedelta(days=365 * p["age"] + random.randint(0, 364))
        rows.append((f"CLI-{run}-{i:07d}", f"{first} {last}", dob, f"XX{random.randint(100000, 999999)}",
                     f"{first.lower()}.{last.lower().replace(' ', '')}{i}@example-synthetic.test",
                     f"+212{random.randint(600000000, 799999999)}", f"{random.randint(1, 250)} Rue {random.choice(LAST)}",
                     random.choice(REGIONS[p["region"]])))
        portfolio.append(p)
    ids = insert(conn, "CLIENTS", ["client_code", "full_name", "date_of_birth", "national_id_masked", "email", "phone", "address", "city"],
                 rows, "client_id", "CLI", run)
    for p, cid in zip(portfolio, ids):
        p["id"] = cid

    # ---------------------------------------------------------------- policies
    pol_rows, pol_meta = [], []
    for p in portfolio:
        types = ["HEALTH"]
        if random.random() < (0.55 if p["age"] >= 21 else 0.2): types.append("AUTO")
        if random.random() < 0.25 + 0.1 * min(p["children"], 3): types.append("HOME")
        if random.random() < (0.18 if p["children"] else 0.07): types.append("LIFE")
        if random.random() < 0.08: types.append("TRAVEL")
        for t in types:
            start = today - timedelta(days=random.randint(20, 730))
            dur = 30 if t == "TRAVEL" else 365
            status = random.choices(["ACTIVE", "CANCELLED", "EXPIRED", "SUSPENDED"], [0.78, 0.07, 0.12, 0.03])[0]
            if start + timedelta(days=dur) < today and status == "ACTIVE":
                status = "EXPIRED" if random.random() < 0.3 else "ACTIVE"
            prem = round(premium(t, p), 2)
            pol_rows.append((f"POL-{run}-{len(pol_rows):07d}", p["id"], t, start, start + timedelta(days=dur), max(prem, 50.0), status))
            pol_meta.append((t, p, start, prem))
    pol_ids = insert(conn, "POLICIES", ["policy_number", "client_id", "policy_type", "start_date", "end_date", "premium_amount", "status"],
                     pol_rows, "policy_id", "POL", run)

    # ---------------------------------------------------------------- claims
    clm_rows, clm_meta = [], []
    for pid, (t, p, start, _) in zip(pol_ids, pol_meta):
        years = max((today - start).days, 1) / 365
        n = sum(1 for _ in range(math.ceil(years)) if random.random() < claim_rate(t, p) * min(years, 1))
        for _ in range(n):
            d = start + timedelta(days=random.randint(0, max((today - start).days - 1, 0)))
            amt = round(max(severity(t, p), 150.0), 2)
            st = random.choices(["SUBMITTED", "UNDER_REVIEW", "APPROVED", "REJECTED", "PAID"], [0.08, 0.10, 0.12, 0.12, 0.58])[0]
            clm_rows.append((f"CLM-{run}-{len(clm_rows):07d}", pid, d, random.choice(DESCR[t]), amt, st))
            clm_meta.append((st, amt, d))
    clm_ids = insert(conn, "CLAIMS", ["claim_number", "policy_id", "claim_date", "incident_description", "claim_amount", "status"],
                     clm_rows, "claim_id", "CLM", run)

    # ---------------------------------------------------------------- payments
    pay = []
    for pid, (t, p, start, prem) in zip(pol_ids, pol_meta):
        months = 1 if t == "TRAVEL" else min(24, max(1, (today - start).days // 30))
        inst = round(prem if t == "TRAVEL" else prem / 12, 2)
        for m in range(months):
            when = datetime.combine(start + timedelta(days=30 * m), datetime.min.time()) + timedelta(hours=random.randint(8, 18), minutes=random.randint(0, 59))
            pay.append((f"PRM-{run}-{len(pay):08d}", "PREMIUM", pid, None, max(inst, 5.0), when, random.choices(METHODS, METHOD_W)[0]))
    for cid, (st, amt, d) in zip(clm_ids, clm_meta):
        if st == "PAID":
            when = datetime.combine(d + timedelta(days=random.randint(5, 45)), datetime.min.time()) + timedelta(hours=random.randint(8, 18))
            pay.append((f"STL-{run}-{len(pay):08d}", "CLAIM_SETTLEMENT", None, cid, round(amt * random.uniform(0.7, 1.0), 2), when, "BANK_TRANSFER"))
    insert(conn, "PAYMENTS", ["payment_reference", "payment_type", "policy_id", "claim_id", "amount", "payment_date", "payment_method"],
           pay, "payment_id", "PAY", run)

    cur.execute("BEGIN DBMS_STATS.GATHER_SCHEMA_STATS(USER); END;")
    print(f"[done] {n_clients:,} clients, {len(pol_ids):,} policies, {len(clm_ids):,} claims, {len(pay):,} payments "
          f"in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
