# Runbook: Synthetic Data & Transaction Generator

## Objective

Populate CLIENTS/POLICIES/CLAIMS/PAYMENTS with a realistic, entirely
fictional insurance dataset, and pair every inserted business row with a
TRANSACTION_AUDIT row carrying a unique `transaction_uid`, an Oracle SCN,
and a precise timestamp — the mechanism the Disaster Recovery Lab
(Task #10) will use to measure exact RPO (lost transactions), not an
estimate.

## Design

Two scripts, for two different precision needs:

- `scripts/data/generate_synthetic_data.py` — bulk seeding. One SCN per
  *batch* (fetched once before each `executemany`), not per row — bulk
  seeding doesn't need per-row SCN granularity, and per-row would mean
  thousands of extra round trips for no benefit.
- `scripts/data/insert_marker.py` — one business row + one audit row +
  one SCN, in one transaction, every time it's called. This is the
  precision instrument: run it immediately before a DR Lab scenario
  intentionally breaks something, capture its JSON output
  (`transaction_uid`, `scn`, `event_timestamp`), then after recovery
  check whether that exact `transaction_uid` is still present — that
  answers "how much, exactly, did we lose" without guessing.

Both connect as `insurance_app` via `python-oracledb` in **thin mode**
(pure Python, no Oracle Instant Client needed on the host — Oracle itself
stays inside the `oracle-free` container; these scripts just connect to
its exposed port 1521 from the host).

## Key commands

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # one-time

set -a; source .env; set +a
scripts/data/generate_synthetic_data.sh          # bulk seed (idempotent)
scripts/data/insert_marker.sh "before L1 backup"  # one precise marker
```

## Real execution evidence (2026-12-12)

- Small-scale test (20/30/15 targets) ran clean, then re-run confirmed
  idempotent skip behavior (no duplicate rows).
- Full-scale run (targets from `.env`: 2000/3000/1500) completed in
  **1.3 seconds**, producing 2000 CLIENTS + 3000 POLICIES + 1500 CLAIMS +
  3714 PAYMENTS = **10214 business rows**, matched by exactly **10214**
  distinct `TRANSACTION_AUDIT.transaction_uid` values — a 1:1 pairing,
  verified by query, not assumed.
- FK integrity verified directly: 0 orphan POLICIES (missing CLIENTS), 0
  orphan CLAIMS (missing POLICIES).
- `insert_marker.sh` tested live: returned
  `{"transaction_uid": "MARK-...", "client_id": 2002, "scn": 6330452,
  "event_timestamp": "2026-12-12T18:23:46.732619", ...}` — a real,
  committed, independently queryable row.

## Bugs hit and fixed while building this

- `random_past_date(days_min, days_max)` was called with the arguments
  backwards in three places (`random_past_date(365*75, 365*18)` for date
  of birth, etc.) — `random.randint(a, b)` requires `a <= b`, so this
  raised `ValueError: empty range in randint(...)` immediately on the
  first run. Fixed by correcting every call site and clarifying the
  function's parameter semantics (`days_ago_min`/`days_ago_max`) in its
  docstring so the direction can't be misread again.
- `ORA-12899: value too large for column CLIENT_CODE` — the original
  per-run tag was a 14-digit timestamp (`CLI-20261212183045-000000`),
  overflowing `VARCHAR2(20)`. Fixed by shortening the run tag to 6 digits
  (`f"{int(time.time()) % 1000000:06d}"`), which fits every `*_code`/
  `*_number` column with room to spare.
- Initial design fetched newly-inserted IDs back with
  `SELECT ... WHERE code IN (:1, :2, ..., :2000)` — this would have hit
  `ORA-01795` (Oracle's 1000-expression limit on an `IN`-list) the moment
  a batch exceeded 1000 rows. Caught before it ran at full scale by
  reasoning through the dataset-size config, not by hitting the error;
  replaced with `fetch_newest_ids()`, which relies on the IDENTITY
  columns being monotonic and this script being the only writer during a
  generation run — no `IN`-list, no row-count ceiling.
- Confirmed (not assumed) that Oracle's `IDENTITY` sequence does **not**
  roll back with a failed transaction: after the first broken run failed
  mid-`executemany`, the next successful run's `CLIENTS` rows started at
  `client_id=21`, not `1`, even though 0 rows existed beforehand. Expected
  Oracle behavior, not a bug — noted here since it's a real, observed gap
  in the ID sequence worth explaining if a professor asks "why don't your
  IDs start at 1?".

## Possible professor questions

- *"Why not use `DBMS_FLASHBACK.GET_SYSTEM_CHANGE_NUMBER` with SYSDBA
  instead of granting it to the app user?"* — least privilege: the app
  user only needs to *read* the current SCN to stamp its own audit rows;
  it never needs SYSDBA for anything, and granting one narrow EXECUTE on
  a read-only SCN function is a far smaller privilege expansion than
  connecting as SYSDBA ever would be.
- *"Isn't fetching the SCN before `COMMIT` technically the wrong SCN?"*
  — yes, acknowledged directly: the fetched value is the current SCN at
  that instant, not necessarily the exact SCN the commit itself is
  assigned (which happens microseconds later). For `insert_marker.py`'s
  purpose — establishing a conservative "transactions at or after this
  SCN might be at risk" boundary for RPO measurement — this is a safe,
  documented approximation, not a hidden inaccuracy.
- *"Why does the bulk generator use one SCN per batch instead of per
  row?"* — performance, and because bulk seeding isn't simulating a
  real operational timeline; nothing downstream needs row-level SCN
  precision from the bulk data. `insert_marker.py` exists specifically
  for the cases that do.
