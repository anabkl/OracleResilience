# Runbook 05 — Disaster Recovery Lab (Scenarios A, B, C)

All three mandatory DR Lab scenarios executed for real against the on-demand
`db-recovery` sandbox (never against the live `oracle-free`). Evidence logs:
`evidence/logs/dr-lab/`. Scripts: `rman/recovery/*.rman` +
`scripts/recovery/run_recovery_rman.sh`.

## Pre-drill setup

1. Fresh Level 0 + archivelog backup taken against `oracle-free` to capture
   the real full-scale synthetic dataset (2000/3000/1500/3714 rows, 10214
   matched audit rows) — the secondary copy used for Scenario A had been
   taken before that dataset existed, so it was refreshed first. Verified
   via `LIST BACKUP SUMMARY` and SHA-256-checked secondary sync (7 new
   pieces, 0 failures).
2. `oracle-free` stopped (authorized per ADR-0003 §8, non-destructive,
   restarted at the end) to free memory headroom under the ~3.83 GiB
   Docker VM ceiling; `db-recovery` brought up via
   `docker compose --profile recovery up -d db-recovery`.
3. db-recovery's own first-boot default database (same image, same
   template → same DBID by coincidence, confirmed via `V$DATABASE`) is
   disposable; it is discarded in Scenario A's first step.

## Scenario A — Full Database Recovery

**Procedure:** `SHUTDOWN IMMEDIATE` (discard default DB) → `STARTUP NOMOUNT`
→ `SET DBID 1514744599` → `SET CONTROLFILE AUTOBACKUP FORMAT ... ` →
`RESTORE CONTROLFILE FROM AUTOBACKUP` → `ALTER DATABASE MOUNT` →
`CATALOG START WITH '/backups/secondary' NOPROMPT` → `RESTORE DATABASE` →
`RECOVER DATABASE` → `ALTER DATABASE OPEN RESETLOGS`.

**Real finding:** `RECOVER DATABASE` hit `RMAN-06054: media recovery
requesting unknown archived log for thread 1 with sequence 45` — the
*current*, not-yet-archived online redo log of `oracle-free` at backup
time was never captured by any archivelog backup (by definition — it
hadn't been archived yet). RMAN recovered through sequence 44 and RMAN
itself proceeded to `ALTER DATABASE OPEN RESETLOGS` at that point rather
than aborting the whole script. **This is the real, measured RPO
boundary**: any transaction sitting only in the still-current online
redo log of a fully-lost primary is unrecoverable from backups alone,
independent of backup frequency — a genuine finding, not a bug to hide.
Since no new business transactions occurred after the Level 0 backup,
zero business rows were actually lost.

**Verified outcome:** CDB `FREE` and PDB `FREEPDB1` both opened
`READ WRITE`. Row counts matched the pre-backup state exactly: 2001
clients, 3000 policies, 1500 claims, 3714 payments, 10215 audit rows
(2000+1 marker, 10214+1 marker). The specific test marker transaction
(`MARK-c0aa66288a9140f3983e7620c038dfed`, SCN 6330452) was present with
its exact SCN preserved.

**Measured RTO (core RMAN work only, via `V$RMAN_STATUS`):** 46 seconds
(restore 33s + failed/bounded recover 1s + open resetlogs + list). Well
within the ≤60-minute target in `docs/architecture/rpo-rto-targets.md`.
Excludes container cold-boot (~3 min, a one-time cost of this Docker
image's first-boot default-database creation, not inherent to RMAN
recovery) and a first attempt that hit a scripting defect (below).

**Real bug hit and fixed:** ran the recovery script directly via
`rman target / <<EOF @file arg1 arg2 EOF` instead of through a
substitution wrapper — hit the exact same `@file arg1 arg2`-over-piped-
stdin mis-parse documented in `02-rman-backup-engine.md` for the backup
scripts. Fixed by building `scripts/recovery/run_recovery_rman.sh`,
applying the same host-side `&N` substitution pattern before `docker cp`-
ing the file in, this time for `db-recovery`. Used for Scenarios B and C
without hitting the bug again. Full failed-attempt log preserved at
`evidence/logs/dr-lab/scenario_a_attempt1_syntax_bug.log`.

## Scenario B — Datafile/Tablespace Recovery

A dedicated throwaway tablespace `TBS_DR_DRILL` (never real insurance
data) was created inside the already-recovered `FREEPDB1`, with a small
table and 3 rows, backed up (`BACKUP DATAFILE 27`), then its datafile was
deleted at the OS level while the tablespace was still online — a
realistic single-disk-failure simulation — while the rest of the database
(2001 clients) stayed fully available throughout.

**Real findings (both genuine multitenant RMAN scoping issues, not
scripting bugs):**
- RMAN connected at the CDB root cannot resolve a PDB-local tablespace by
  name for `BACKUP`/`RESTORE`/`RECOVER TABLESPACE` — tried both
  `TABLESPACE TBS_DR_DRILL` and the documented
  `TABLESPACE "FREEPDB1:TBS_DR_DRILL"` syntax; both gave
  `RMAN-06019: could not translate tablespace name`. Fixed by using the
  absolute datafile number (`V$DATAFILE.FILE#`, unique CDB-wide) instead:
  `BACKUP/RESTORE/RECOVER DATAFILE 27`, which RMAN resolves unambiguously
  regardless of container.
- RMAN's own `SQL "ALTER TABLESPACE ... OFFLINE/ONLINE"` command hits the
  same root-vs-PDB scoping problem (`ORA-00959: tablespace does not
  exist`). Fixed by moving those two statements out of the `.rman` file
  entirely, run instead via a plain `sqlplus` session with
  `ALTER SESSION SET CONTAINER = FREEPDB1` first — `rman/recovery/restore_tablespace.rman`
  now only does the part RMAN resolves unambiguously (restore+recover by
  file number).

**Verified outcome:** all 3 drill rows present after recovery; tablespace
back `ONLINE`; main schema (2001 clients) was never taken offline or
affected — the key practical advantage of tablespace-level over full-
database recovery for a single-file failure.

**Measured RTO:** 6 seconds (restore 2s + recover <1s, via
`V$RMAN_STATUS`) — far faster than Scenario A, as expected for a single
50 MB datafile versus the whole multi-GB database.

## Scenario C — Point-in-Time Recovery (PITR)

Run in place (restore over the same, already-open `db-recovery` instance
— the common real-world PITR shape: "something bad just happened, roll
this database back to just before it"), rather than from scratch.

**Procedure:**
1. Inserted a "good" marker row + captured its SCN via
   `DBMS_FLASHBACK.GET_SYSTEM_CHANGE_NUMBER()` (SCN **6333910**).
2. Inserted two "bad" rows, then **deleted a real business row**
   (`client_id = 2002`, clients count 2001 → 2000) to simulate an
   accidental-deletion incident — then forced an archived-log switch so
   this redo was durably archived.
3. `SHUTDOWN IMMEDIATE` → `STARTUP MOUNT` → `RUN { SET UNTIL SCN 6333910;
   RESTORE DATABASE; RECOVER DATABASE; }` → `ALTER DATABASE OPEN
   RESETLOGS`.

**Verified outcome — exact, business-data-level proof of PITR:**
- The "good" marker row: **present**.
- Both "bad" rows (inserted after the marker): **correctly absent**.
- `client_id = 2002`: **restored** (clients count back to 2001).

This is as precise as PITR verification gets: a real accidental deletion,
reversed by recovering to an exact SCN captured immediately before it,
with the intervening erroneous inserts provably discarded — not merely a
successful `RESTORE`/`RECOVER` exit code.

**Measured RTO:** 37 seconds total (restore 11s + recover 1s +
`ALTER DATABASE OPEN RESETLOGS` + list, via `V$RMAN_STATUS`).

## Post-drill

`db-recovery` torn down (`docker compose --profile recovery down`,
container+network removed, named volume left in place for a future
drill); `oracle-free` restarted. Confirmed afterward: `oracle-free` open,
`ARCHIVELOG` mode intact, 2001 clients present, unchanged — the live
instance was never written to during the entire lab.

## Summary against targets (`docs/architecture/rpo-rto-targets.md`)

| Scenario | RTO target | RTO measured | RPO finding |
|---|---|---|---|
| A — Full DB | ≤ 60 min | 46 s (core RMAN work) | Bounded by last archived (not just backed-up) redo log; 0 business rows lost in this run since none were generated after the backup |
| B — Datafile | ≤ 60 min | 6 s | 0 rows lost (tablespace-local failure, rest of DB stayed online) |
| C — PITR | ≤ 60 min | 37 s | 0 rows lost *relative to the chosen recovery point* — exactly the data after that point (as intended) was discarded |

All three scenarios comfortably met the ≤60-minute RTO target on this
lab-scale dataset. The Scenario A finding about current/unarchived redo
is the one substantive RPO caveat worth carrying into the report: RPO is
bounded not just by backup *frequency* but by whether the current online
redo log itself survives the disaster or can be force-archived
immediately before declaring one.
