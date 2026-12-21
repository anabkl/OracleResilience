#!/usr/bin/env python3
"""OracleResilience — continuous business workload + RPO ledger.

Simulates the insurance company's live activity: every --interval seconds it
commits one premium PAYMENT plus its TRANSACTION_AUDIT row (one business
transaction), tagged with a sequence number (STREAM-<run>-<seq>).

For every commit that Oracle acknowledges, one line is appended to a local
ledger file *outside* the database (evidence/metrics/ledger_<run>.jsonl):
    {"seq": 42, "uid": "...", "committed_at": "...", "scn": 123}

That ledger is the ground truth for RPO measurement. After a disaster and a
recovery, scripts/dr/dr_lab.py reads the highest sequence number that
survived in the recovered database and compares it with the ledger:
    lost transactions = ledger entries with seq > last recovered seq
    observed RPO      = incident time - commit time of last recovered txn
No estimate, no assumption: every acknowledged commit is accounted for.

The stream tolerates the database disappearing (that is the point): on a
connection error it logs, waits, and keeps retrying until stopped.

Usage:
  .venv/bin/python3 scripts/workload/transaction_stream.py --run-id demo1 [--interval 2]
Stop with Ctrl+C or SIGTERM.
"""
import argparse
import json
import os
import random
import signal
import sys
import time
import uuid
from datetime import datetime, timezone

import oracledb

STOP = False


def _stop(*_):
    global STOP
    STOP = True


def connect():
    return oracledb.connect(
        user=os.environ["APP_SCHEMA_USER"],
        password=os.environ["APP_SCHEMA_PASSWORD"],
        dsn=f"localhost:{os.environ.get('ORACLE_HOST_PORT', '1521')}/{os.environ.get('ORACLE_PDB_NAME', 'FREEPDB1')}",
        tcp_connect_timeout=3,
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--interval", type=float, default=2.0)
    ap.add_argument("--ledger-dir", default="evidence/metrics")
    args = ap.parse_args()

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    os.makedirs(args.ledger_dir, exist_ok=True)
    ledger_path = os.path.join(args.ledger_dir, f"ledger_{args.run_id}.jsonl")
    seq = 0
    if os.path.exists(ledger_path):
        with open(ledger_path) as f:
            for line in f:
                seq = max(seq, json.loads(line)["seq"])

    conn = None
    policy_ids = []
    print(f"[stream] run={args.run_id} interval={args.interval}s ledger={ledger_path}", flush=True)
    while not STOP:
        try:
            if conn is None:
                conn = connect()
                cur = conn.cursor()
                cur.execute("SELECT policy_id FROM POLICIES WHERE status = 'ACTIVE' FETCH FIRST 500 ROWS ONLY")
                policy_ids = [r[0] for r in cur.fetchall()] or [None]
                print("[stream] connected", flush=True)
            nxt = seq + 1
            uid = f"STREAM-{args.run_id}-{nxt:06d}"
            cur = conn.cursor()
            pid_var = cur.var(int)
            cur.execute(
                """INSERT INTO PAYMENTS (payment_reference, payment_type, policy_id, amount, payment_method)
                   VALUES (:1, 'PREMIUM', :2, :3, :4) RETURNING payment_id INTO :5""",
                [f"STR-{nxt:06d}-{uuid.uuid4().hex[:10]}", random.choice(policy_ids), round(random.uniform(150, 2500), 2),
                 random.choice(["BANK_TRANSFER", "CARD"]), pid_var],
            )
            cur.execute("SELECT DBMS_FLASHBACK.GET_SYSTEM_CHANGE_NUMBER() FROM dual")
            scn = cur.fetchone()[0]
            cur.execute(
                """INSERT INTO TRANSACTION_AUDIT (transaction_uid, table_name, operation, record_pk,
                                                 generated_by, event_scn, notes)
                   VALUES (:1, 'PAYMENTS', 'INSERT', :2, 'WORKLOAD_STREAM', :3, :4)""",
                [uid, str(pid_var.getvalue()[0]), scn, f"seq={nxt}"],
            )
            conn.commit()
            seq = nxt
            committed_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
            with open(ledger_path, "a") as f:
                f.write(json.dumps({"seq": seq, "uid": uid, "committed_at": committed_at, "scn": scn}) + "\n")
            if seq % 10 == 0:
                print(f"[stream] committed seq={seq} scn={scn}", flush=True)
        except oracledb.Error as exc:
            # Not acknowledged -> not in the ledger; the same number is retried.
            # ORA-00001 on retry means the previous commit DID reach the
            # database but its acknowledgement was lost with the connection:
            # record it so the ledger stays the exact truth.
            if "ORA-00001" in str(exc):
                seq = nxt
                with open(ledger_path, "a") as f:
                    f.write(json.dumps({"seq": seq, "uid": uid, "committed_at": None,
                                        "scn": None, "note": "commit ack lost"}) + "\n")
            print(f"[stream] {datetime.now(timezone.utc).isoformat(timespec='seconds')} "
                  f"database unavailable: {str(exc).splitlines()[0]}", flush=True)
            try:
                if conn is not None:
                    conn.close()
            except oracledb.Error:
                pass
            conn = None
            time.sleep(2)
            continue
        time.sleep(args.interval)
    if conn is not None:
        try:
            conn.close()
        except oracledb.Error:
            pass
    print(f"[stream] stopped at seq={seq}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
