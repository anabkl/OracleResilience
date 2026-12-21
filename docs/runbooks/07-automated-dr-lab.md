# Runbook 07 — Automated DR Lab (scenarios A, B, C with measured MTTD / RTO / RPO)

Replaces the manual procedure of runbook 05 (kept for history). Everything
below is executed by `scripts/dr/dr_lab.py`; this runbook explains each step
so an on-call DBA can also run it **by hand**.

```bash
scripts/dr/run_scenario.sh B          # datafile loss, repaired online
scripts/dr/run_scenario.sh C          # human error, PDB point-in-time recovery
scripts/dr/run_scenario.sh A --gap 60 # site disaster, rebuild from the separate copy
scripts/dr/run_scenario.sh all        # B, C, then A
docker compose up -d db-primary       # after A: bring the "lost" site back
```

Evidence of every run: `evidence/dr-lab/<run_id>/` (one log per step,
passwords masked, the RPO ledger, `result.json`) and one line per run in
`evidence/metrics/dr_results.jsonl`.

## How the numbers are measured

| Metric | Start | Stop | Source |
|---|---|---|---|
| **MTTD** (mean time to detect) | fault injected | probe sees it | wall clock, ms |
| **RTO** (end to end) | detection | business data available again | wall clock, ms |
| **RMAN time** | RMAN step starts | RMAN step returns | per-step timer |
| **RPO** | — | — | ledger: incident time minus commit time of the last surviving transaction |

During every drill `scripts/workload/transaction_stream.py` commits one
premium payment every 2 s and writes each **acknowledged** commit to a ledger
file outside the database. After recovery the script reads the highest
sequence number that survived. Lost transactions are counted, not estimated.

## Scenario B — datafile loss (media failure)

| Step | Command (by hand) |
|---|---|
| 1. Fault | `docker exec <primary> rm /opt/oracle/oradata/FREE/FREEPDB1/tbs_insurance_data01.dbf` |
| 2. Detect | `ALTER SYSTEM CHECK DATAFILES;` then `SELECT file#, error FROM v$datafile_header WHERE error IS NOT NULL;` → `CANNOT OPEN FILE` |
| 3. Isolate | in the PDB: `ALTER DATABASE DATAFILE 25 OFFLINE;` (rest of the DB stays open) |
| 4. Repair | RMAN as SYSBACKUP: `RESTORE DATAFILE 25; RECOVER DATAFILE 25;` |
| 5. Resume | in the PDB: `ALTER DATABASE DATAFILE 25 ONLINE;` |
| 6. Verify | row counts identical, ledger: 0 lost commits |

Why by **file number**: RMAN connected to the CDB root cannot resolve a
PDB-local tablespace name (`RMAN-06019`, found in the MVP). File numbers are
unique CDB-wide.

Expected: RPO = 0 (complete recovery: archived + online redo are intact).

## Scenario C — human error (logical corruption)

| Step | Command (by hand) |
|---|---|
| 1. Good point | `SELECT current_scn FROM v$database;` (in production: LogMiner or the audit trail gives the SCN just before the bad statement) |
| 2. Fault | `DELETE FROM insurance_app.payments WHERE payment_type='CLAIM_SETTLEMENT'; COMMIT;` |
| 3. Detect | integrity check: settlement count drops (664 → 0) |
| 4. Isolate | root: `ALTER PLUGGABLE DATABASE FREEPDB1 CLOSE IMMEDIATE;` |
| 5. Repair | RMAN as SYSBACKUP: `RUN { SET UNTIL SCN <scn>; RESTORE PLUGGABLE DATABASE FREEPDB1; RECOVER PLUGGABLE DATABASE FREEPDB1; } ALTER PLUGGABLE DATABASE FREEPDB1 OPEN RESETLOGS;` |
| 6. Protect | new Level 0 backup immediately (see lesson below) |
| 7. Verify | 664 settlements back; ledger counts the legitimate commits made between the SCN and the error (they are rolled back by design) |

Only the insurance PDB rewinds; CDB$ROOT and any other PDB stay open.

**Lesson learned (found by this lab):** a PDB `OPEN RESETLOGS` creates a new
PDB incarnation. A later *CDB-wide* restore from backups taken before it
stopped at the PITR SCN with `ORA-01196: file 1 is inconsistent due to a
failed media recovery session`. Fix: take a new Level 0 right after any PITR
(now automatic in the drill), which is also Oracle's recommendation.

## Scenario A — site disaster (total loss of the primary)

| Step | Command (by hand) |
|---|---|
| 1. Fault | `docker kill <primary>` (server and its disks considered destroyed) |
| 2. Detect | primary unreachable |
| 3. Recovery server | `docker compose --profile recovery up -d db-recovery` |
| 4. Clean slate | `SHUTDOWN ABORT`; delete the template database files of the recovery image; `STARTUP NOMOUNT` |
| 5. Control file | RMAN: `SET DBID <dbid>; RESTORE CONTROLFILE FROM '/backups/secondary/autobackup_c-<dbid>-<date>-<nn>.bkp'; ALTER DATABASE MOUNT; CATALOG START WITH '/backups/secondary/' NOPROMPT;` |
| 6. Find the limit | `SELECT MAX(sequence#) FROM v$backup_redolog;` = newest archived log in the copy |
| 7. Restore | `RUN { SET UNTIL SEQUENCE <max+1> THREAD 1; RESTORE DATABASE; RECOVER DATABASE; }` |
| 8. Open | `ALTER DATABASE OPEN RESETLOGS; ALTER PLUGGABLE DATABASE ALL OPEN;` |
| 9. Verify | row counts, ledger RPO |

The DBID is read from the autobackup file name (`c-<DBID>-…`), so the
procedure needs nothing from the lost site.

**Two lessons learned:**
1. *Permissions*: pieces copied by `docker cp` were owned by the host user with
   mode 0660, so `oracle` (uid 54321) in the recovery container could not read
   them; RMAN reported `RMAN-06172 ... file header is corrupted`, which is
   misleading. Fix: the sync step sets every piece to 0444 (readable, and
   immutable by accident).
2. *Clean slate*: the recovery image ships a template database with the **same
   DBID**. Its own online redo logs were picked up by `RECOVER` as if they were
   ours (`archived log ... is already on disk as file .../redo02.log`), leaving
   datafile 1 inconsistent. Fix: wipe the template files before
   `STARTUP NOMOUNT`, and bound recovery with `SET UNTIL SEQUENCE`.

Expected: RPO ≈ time since the last archivelog backup that reached the
separate copy (≤ 15 min with the production schedule).
