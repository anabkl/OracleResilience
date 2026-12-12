#!/usr/bin/env python3
"""OracleResilience — inserts exactly one precisely-timestamped,
precisely-SCN'd "marker" transaction: a single CLIENTS row plus its
TRANSACTION_AUDIT row, in the same transaction, with the SCN fetched
immediately before commit. This is the precision instrument the
Disaster Recovery Lab (Task #10) needs — run once right before
intentionally breaking something, then after recovery, check whether
this exact transaction_uid survived to compute exact RPO (not an
estimate): any synthetic transaction committed after this marker's SCN
that is missing post-recovery is lost data; this marker itself is the
last-known-good reference point.

Unlike generate_synthetic_data.py (which fetches one SCN per bulk batch
for performance), this script pairs one business row with one audit row
with one SCN per call, by design — this is the one place in the project
where that level of precision matters.

Prints a single JSON line to stdout (machine-parseable by the Bash DR Lab
scripts that will call this) with: transaction_uid, scn, event_timestamp.
Nothing else goes to stdout, so `scripts/data/insert_marker.sh` output
can be safely parsed with `json.loads` by whatever calls it.

Usage (via the Bash wrapper, which loads .env first):
  scripts/data/insert_marker.sh [optional free-text note]
"""
import json
import os
import sys
import uuid

import oracledb


def env(name: str, default=None):
    return os.environ.get(name, default)


def connect() -> oracledb.Connection:
    dsn = f"localhost:{env('ORACLE_HOST_PORT')}/{env('ORACLE_PDB_NAME')}"
    return oracledb.connect(
        user=env("APP_SCHEMA_USER"),
        password=env("APP_SCHEMA_PASSWORD"),
        dsn=dsn,
    )


def main() -> int:
    note = sys.argv[1] if len(sys.argv) > 1 else "DR Lab marker"
    marker_uid = f"MARK-{uuid.uuid4().hex}"

    conn = connect()
    try:
        cur = conn.cursor()
        client_code = f"MRK-{uuid.uuid4().hex[:12]}"
        id_var = cur.var(int)
        cur.execute(
            """INSERT INTO CLIENTS
                 (client_code, full_name, date_of_birth, national_id_masked, city)
               VALUES (:1, :2, DATE '2000-01-01', :3, 'Casablanca')
               RETURNING client_id INTO :4""",
            [client_code, f"DR Lab Marker {marker_uid}", "XX000000", id_var],
        )
        new_client_id = id_var.getvalue()[0]

        cur.execute("SELECT DBMS_FLASHBACK.GET_SYSTEM_CHANGE_NUMBER() FROM dual")
        scn = cur.fetchone()[0]

        ts_var = cur.var(oracledb.DB_TYPE_TIMESTAMP)
        cur.execute(
            """INSERT INTO TRANSACTION_AUDIT
                 (transaction_uid, table_name, operation, record_pk, event_scn, notes)
               VALUES (:1, 'CLIENTS', 'INSERT', :2, :3, :4)
               RETURNING event_timestamp INTO :5""",
            [marker_uid, str(new_client_id), scn, note, ts_var],
        )
        event_timestamp = ts_var.getvalue()[0]
        conn.commit()
    finally:
        conn.close()

    print(json.dumps({
        "transaction_uid": marker_uid,
        "client_id": new_client_id,
        "scn": scn,
        "event_timestamp": event_timestamp.isoformat(),
        "note": note,
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
