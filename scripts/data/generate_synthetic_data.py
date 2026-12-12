#!/usr/bin/env python3
"""OracleResilience — synthetic insurance dataset generator.

Seeds CLIENTS/POLICIES/CLAIMS/PAYMENTS with entirely fictional data (no
real personal information of any kind — names/addresses are drawn from
small static lists for a Moroccan-flavored but synthetic insurance
dataset) and pairs every inserted business row with a TRANSACTION_AUDIT
row, so the dataset itself carries the evidence trail the Disaster
Recovery Lab (Task #10) will later correlate against.

Design note on SCN precision: this script fetches one SCN per *batch*
(via DBMS_FLASHBACK.GET_SYSTEM_CHANGE_NUMBER(), granted to the app user —
see database/users/03_grant_flashback_scn.sql) immediately before each
batch insert, not one SCN per row — bulk seeding doesn't need per-row
SCN granularity. For the precise, single-transaction markers that actual
RPO measurement depends on (used right before a DR Lab scenario
intentionally breaks something), see insert_marker.py instead, which
pairs one business row with one audit row with one SCN in one commit.

Idempotent at the table level: if a table already has at least as many
rows as its configured target, generation for that table is skipped
entirely rather than appending more — re-running this script is safe.

Usage (via the Bash wrapper, which loads .env first):
  scripts/data/generate_synthetic_data.sh
"""
import os
import random
import sys
import time
import uuid
from datetime import date, timedelta

import oracledb

FIRST_NAMES = [
    "Youssef", "Imane", "Omar", "Salma", "Yassine", "Nour", "Karim", "Lina",
    "Hamza", "Sara", "Anas", "Meryem", "Reda", "Hiba", "Mehdi", "Fatima",
    "Ayoub", "Zineb", "Soufiane", "Khadija", "Amine", "Rania", "Walid", "Dounia",
]
LAST_NAMES = [
    "Benali", "El Fassi", "Tazi", "Chraibi", "Berrada", "Alaoui", "Idrissi",
    "Bennani", "Lahlou", "Saidi", "Mansouri", "Qadiri", "Zaki", "Haddou",
    "Bakkali", "Ouali", "Sabir", "Jamal", "Bouzid", "Cherkaoui",
]
CITIES = [
    "Casablanca", "Rabat", "Marrakech", "Fes", "Tangier", "Agadir",
    "Meknes", "Oujda", "Kenitra", "Tetouan",
]
POLICY_TYPES = ["AUTO", "HOME", "HEALTH", "LIFE", "TRAVEL"]
POLICY_STATUSES = ["ACTIVE", "CANCELLED", "EXPIRED", "SUSPENDED"]
POLICY_STATUS_WEIGHTS = [0.70, 0.10, 0.15, 0.05]
CLAIM_STATUSES = ["SUBMITTED", "UNDER_REVIEW", "APPROVED", "REJECTED", "PAID"]
CLAIM_STATUS_WEIGHTS = [0.15, 0.15, 0.15, 0.10, 0.45]
PAYMENT_METHODS = ["BANK_TRANSFER", "CARD", "CHECK", "CASH"]


def env(name: str, default=None):
    return os.environ.get(name, default)


def connect() -> oracledb.Connection:
    dsn = f"localhost:{env('ORACLE_HOST_PORT')}/{env('ORACLE_PDB_NAME')}"
    return oracledb.connect(
        user=env("APP_SCHEMA_USER"),
        password=env("APP_SCHEMA_PASSWORD"),
        dsn=dsn,
    )


def current_scn(cur) -> int:
    cur.execute("SELECT DBMS_FLASHBACK.GET_SYSTEM_CHANGE_NUMBER() FROM dual")
    return cur.fetchone()[0]


def table_row_count(cur, table: str) -> int:
    cur.execute(f"SELECT COUNT(*) FROM {table}")  # table name is a fixed internal constant, never user input
    return cur.fetchone()[0]


def fetch_newest_ids(cur, table: str, pk_col: str, n: int) -> list[int]:
    # Avoids ORA-01795 (max 1000 expressions in an IN-list) by never
    # building an IN-list at all: since this script is the only writer
    # during a generation run and every PK here is a monotonically
    # increasing IDENTITY column, the n most-recently-inserted rows are
    # exactly the n rows with the largest id — valid regardless of n.
    cur.execute(f"SELECT {pk_col} FROM {table} ORDER BY {pk_col} DESC FETCH FIRST {n} ROWS ONLY")
    return [r[0] for r in cur.fetchall()]


def insert_audit_batch(cur, scn: int, table_name: str, operation: str, record_pks: list[str], run_tag: str):
    rows = [
        (f"SYN-{run_tag}-{table_name}-{i}-{uuid.uuid4().hex[:16]}", table_name, operation, pk, scn,
         f"bulk synthetic seed, batch scn={scn}")
        for i, pk in enumerate(record_pks)
    ]
    cur.executemany(
        """INSERT INTO TRANSACTION_AUDIT
             (transaction_uid, table_name, operation, record_pk, event_scn, notes)
           VALUES (:1, :2, :3, :4, :5, :6)""",
        rows,
    )


def random_past_date(days_ago_min: int, days_ago_max: int) -> date:
    """A random date between `days_ago_max` and `days_ago_min` days before today
    (days_ago_min must be <= days_ago_max — it's how close to today, not how old)."""
    return date.today() - timedelta(days=random.randint(days_ago_min, days_ago_max))


def generate_clients(conn, run_tag: str, target: int) -> list[int]:
    cur = conn.cursor()
    existing = table_row_count(cur, "CLIENTS")
    if existing >= target:
        print(f"[clients] already has {existing} rows (target {target}) — skipping generation.")
    else:
        to_create = target - existing
        print(f"[clients] generating {to_create} rows...")
        rows = []
        for i in range(to_create):
            first, last = random.choice(FIRST_NAMES), random.choice(LAST_NAMES)
            rows.append((
                f"CLI-{run_tag}-{existing + i:06d}",
                f"{first} {last}",
                random_past_date(365 * 18, 365 * 75),
                f"XX{random.randint(100000, 999999)}",
                f"{first.lower()}.{last.lower()}@example-synthetic.test",
                f"+212{random.randint(600000000, 799999999)}",
                f"{random.randint(1, 200)} Rue {last}",
                random.choice(CITIES),
            ))
        scn = current_scn(cur)
        cur.executemany(
            """INSERT INTO CLIENTS
                 (client_code, full_name, date_of_birth, national_id_masked, email, phone, address, city)
               VALUES (:1, :2, :3, :4, :5, :6, :7, :8)""",
            rows,
        )
        new_ids = fetch_newest_ids(cur, "CLIENTS", "client_id", len(rows))
        insert_audit_batch(cur, scn, "CLIENTS", "INSERT", [str(i) for i in new_ids], run_tag)
        conn.commit()
        print(f"[clients] inserted {len(new_ids)} rows, scn={scn}.")

    cur.execute("SELECT client_id FROM CLIENTS")
    return [r[0] for r in cur.fetchall()]


def generate_policies(conn, run_tag: str, target: int, client_ids: list[int]) -> list[tuple]:
    cur = conn.cursor()
    existing = table_row_count(cur, "POLICIES")
    if existing >= target:
        print(f"[policies] already has {existing} rows (target {target}) — skipping generation.")
    else:
        to_create = target - existing
        print(f"[policies] generating {to_create} rows...")
        rows = []
        for i in range(to_create):
            start = random_past_date(30, 365 * 3)
            rows.append((
                f"POL-{run_tag}-{existing + i:06d}",
                random.choice(client_ids),
                random.choice(POLICY_TYPES),
                start,
                start + timedelta(days=365),
                round(random.uniform(200, 8000), 2),
                random.choices(POLICY_STATUSES, weights=POLICY_STATUS_WEIGHTS)[0],
            ))
        scn = current_scn(cur)
        cur.executemany(
            """INSERT INTO POLICIES
                 (policy_number, client_id, policy_type, start_date, end_date, premium_amount, status)
               VALUES (:1, :2, :3, :4, :5, :6, :7)""",
            rows,
        )
        new_ids = fetch_newest_ids(cur, "POLICIES", "policy_id", len(rows))
        insert_audit_batch(cur, scn, "POLICIES", "INSERT", [str(i) for i in new_ids], run_tag)
        conn.commit()
        print(f"[policies] inserted {len(new_ids)} rows, scn={scn}.")

    cur.execute("SELECT policy_id, status FROM POLICIES")
    return cur.fetchall()


def generate_claims(conn, run_tag: str, target: int, policy_ids: list[int]) -> list[tuple]:
    cur = conn.cursor()
    existing = table_row_count(cur, "CLAIMS")
    if existing >= target:
        print(f"[claims] already has {existing} rows (target {target}) — skipping generation.")
    else:
        to_create = target - existing
        print(f"[claims] generating {to_create} rows...")
        rows = []
        for i in range(to_create):
            rows.append((
                f"CLM-{run_tag}-{existing + i:06d}",
                random.choice(policy_ids),
                random_past_date(1, 365),
                "Synthetic incident report for lab testing purposes only.",
                round(random.uniform(100, 15000), 2),
                random.choices(CLAIM_STATUSES, weights=CLAIM_STATUS_WEIGHTS)[0],
            ))
        scn = current_scn(cur)
        cur.executemany(
            """INSERT INTO CLAIMS
                 (claim_number, policy_id, claim_date, incident_description, claim_amount, status)
               VALUES (:1, :2, :3, :4, :5, :6)""",
            rows,
        )
        new_ids = fetch_newest_ids(cur, "CLAIMS", "claim_id", len(rows))
        insert_audit_batch(cur, scn, "CLAIMS", "INSERT", [str(i) for i in new_ids], run_tag)
        conn.commit()
        print(f"[claims] inserted {len(new_ids)} rows, scn={scn}.")

    cur.execute("SELECT claim_id, status FROM CLAIMS")
    return cur.fetchall()


def generate_payments(conn, run_tag: str, policy_ids: list[int], paid_claim_ids: list[int]):
    cur = conn.cursor()
    existing = table_row_count(cur, "PAYMENTS")
    expected_min = len(policy_ids) + len(paid_claim_ids)
    if existing >= expected_min:
        print(f"[payments] already has {existing} rows (expected >= {expected_min}) — skipping generation.")
        return

    print(f"[payments] generating {len(policy_ids)} premium + {len(paid_claim_ids)} settlement rows...")
    rows = []
    seq = existing
    for policy_id in policy_ids:
        rows.append((f"PAY-{run_tag}-{seq:06d}", "PREMIUM", policy_id, None,
                      round(random.uniform(100, 3000), 2), random.choice(PAYMENT_METHODS)))
        seq += 1
    for claim_id in paid_claim_ids:
        rows.append((f"PAY-{run_tag}-{seq:06d}", "CLAIM_SETTLEMENT", None, claim_id,
                      round(random.uniform(100, 15000), 2), random.choice(PAYMENT_METHODS)))
        seq += 1

    scn = current_scn(cur)
    cur.executemany(
        """INSERT INTO PAYMENTS
             (payment_reference, payment_type, policy_id, claim_id, amount, payment_method)
           VALUES (:1, :2, :3, :4, :5, :6)""",
        rows,
    )
    pks = [r[0] for r in rows]
    insert_audit_batch(cur, scn, "PAYMENTS", "INSERT", pks, run_tag)
    conn.commit()
    print(f"[payments] inserted {len(rows)} rows, scn={scn}.")


def main() -> int:
    run_tag = f"{int(time.time()) % 1000000:06d}"  # short, fits comfortably in every *_code/*_number VARCHAR2 column
    random.seed(int(env("DATASET_RANDOM_SEED", "42")))

    n_clients = int(env("DATASET_SIZE_CLIENTS", "2000"))
    n_policies = int(env("DATASET_SIZE_POLICIES", "3000"))
    n_claims = int(env("DATASET_SIZE_CLAIMS", "1500"))

    start = time.time()
    conn = connect()
    try:
        client_ids = generate_clients(conn, run_tag, n_clients)
        policy_rows = generate_policies(conn, run_tag, n_policies, client_ids)
        policy_ids = [r[0] for r in policy_rows]
        claim_rows = generate_claims(conn, run_tag, n_claims, policy_ids)
        paid_claim_ids = [r[0] for r in claim_rows if r[1] == "PAID"]
        generate_payments(conn, run_tag, policy_ids, paid_claim_ids)
    finally:
        conn.close()

    elapsed = time.time() - start
    print(f"[done] dataset generation finished in {elapsed:.1f}s.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
