# 12 — Investigation: secondary pieces absent from oracle-free's own catalog

Triggered by an independent technical review that correctly rejected the
first version of `retention_secondary.py`'s logic: treating "this
piece's filename is absent from `V$BACKUP_PIECE WHERE status='A'`" as
proof of obsolescence is not a valid inference. This runbook records the
real investigation that followed, in full, including the parts that
turned out to be wrong — per this project's own "no fabricated results"
rule, an earlier wrong theory doesn't get quietly deleted from history.

## What was originally reported, and why it was wrong

A first pass compared the secondary manifest (63 pieces) against
`SELECT handle FROM v$backup_piece WHERE status='A'` run against the
`FREEPDB1` service, found only 23 rows, and reported 40 pieces as
retention candidates. That number was wrong, for two independent
reasons, found by actually checking rather than assuming:

**1. A real CONTAINER visibility gap (31 of the 40 "missing" pieces).**
The same query against the CDB root service (`FREE`, not `FREEPDB1`)
returned 55 rows for the identical account, not 23. Deeper still,
`SELECT * FROM CONTAINERS(V$BACKUP_PIECE)` — the view Oracle provides
specifically to aggregate a container-scoped fixed view across every
container — returned 70 rows. All of the controlfile autobackups
(`autobackup_c-*.bkp`) and explicit controlfile backups (`FREE_CTL_*`)
that the first pass reported as "orphaned" were fully present and
`status='A'` once queried correctly. **Lesson applied:** any future
script or endpoint that needs the true set of catalogued backup pieces
must use `CONTAINERS(V$BACKUP_PIECE)`, never a plain `V$BACKUP_PIECE`
query scoped to one container. (RMAN's own commands — `REPORT`, `LIST`,
`CROSSCHECK` — are not subject to this restriction; they always see the
full picture for whatever they're connected to. The gap was specific to
ad-hoc SQL diagnostics, not RMAN itself.)

**2. 9 pieces with genuinely zero catalog trace, under any container or
status** (`FREE_L0_035t2o95`, `FREE_L0_048t2o98`, `FREE_L0_0p0h4psv`,
`FREE_L0_109l5r19`, `FREE_L0_1ruhd2tu`, `FREE_L1CUM_0gs13ods`,
`FREE_L1CUM_1ianpf3a`, `FREE_L1DIFF_0bd13odd`, `FREE_L1DIFF_1dflpf1e` —
all from the very first backup-engine testing session, 2026-12-12
~18:10–18:14). Ruled out, with real evidence, not assumption:

- **Controlfile circular-record aging** — the theory the first pass of
  this work settled on. Checked directly:
  `SELECT type, records_total, records_used FROM
  v$controlfile_record_section WHERE type LIKE 'BACKUP%'` showed the
  `BACKUP PIECE` section at **64/1006 records used** — nowhere near
  full. `CONTROL_FILE_RECORD_KEEP_TIME` is 7 days; these records were 3
  days old. Neither mechanism by which Oracle reuses a controlfile
  record slot (section full, or keep-time elapsed) applies. **This
  theory does not hold** and the claim is retracted here.
- **Controlfile recreation/incarnation reset** — `V$DATABASE.CREATED`
  and `RESETLOGS_TIME` are both `30-AUG-26`, long before this project
  existed. No controlfile rebuild has happened.
- **Record-section-full eviction generally** — ruled out by the same
  64/1006 figure above.

**What the evidence does support, without 100% forensic certainty (no
process-level log survives from that exact moment 3 days ago to prove
it conclusively):** these 9 pieces were created during the very first,
heavily-iterative manual testing of the backup engine itself (before
`run_backup_job.sh`'s own job-history tracking existed —
`evidence/metrics/job_history.jsonl`'s earliest entry postdates them).
`crosscheck_and_cleanup.rman`'s `DELETE NOPROMPT EXPIRED BACKUP` removes
a catalog record without touching the physical file (by design — EXPIRED
means RMAN's own CROSSCHECK already decided the file isn't there, so
there's nothing left to delete) — a transient CROSSCHECK false-negative
during that same early, concurrent-operation-heavy testing window
(plausibly worsened by the complete absence, at the time, of the
concurrency locking added in this same pass — see below) is the most
consistent explanation for a real, physically-intact file ending up with
zero catalog trace. Recorded honestly as the most probable explanation,
not a proven one.

## Are these 9 pieces safe to delete?

**No — confirmed by direct test, not inference.** `RUN { SET UNTIL TIME
"TO_DATE('2026-12-13 12:00:00','YYYY-MM-DD HH24:MI:SS')"; RESTORE
DATABASE; RECOVER DATABASE; }` executed for real in the isolated
`db-recovery` sandbox (never `oracle-free`), after `CATALOG START WITH
'/backups/secondary' NOPROMPT` re-discovered every piece — including
these 9 — purely from each piece's own embedded RMAN header metadata
(this does not read or depend on `oracle-free`'s catalog at all, so
db-recovery recognizing them says nothing about whether recataloging
them into `oracle-free` itself would be safe — a separate decision).
RMAN's own restore planner genuinely used
`FREE_L0_0oee4pqe_24_1_1.bkp`/`FREE_L0_0p0h4psv_25_1_1.bkp` (one of the 9)
for the datafile restore. Result: `media recovery complete`, `ALTER
DATABASE OPEN RESETLOGS` succeeded, **2001 clients / 3000 policies**,
`MAX(created_at)` on `clients` = `12-DEC-26 06.23.46 PM` — exactly
consistent with a correct point-in-time restore to the requested moment,
no later (2026-12-15) data present. **These are real, intact, needed
backups.** `oracle-free` was stopped (non-destructive, authorized per
CLAUDE.md rule 2) before this test and restarted afterward; all five
pre-existing coursework schemas (`HR`, `LAB_OWNER`, `LAB_READER`,
`TESTUSER`, `PDBADMIN`) were confirmed still present afterward.

`REPORT OBSOLETE` (the real, currently-configured 7-day recovery-window
policy) names **zero** obsolete backups right now — fully consistent
with this finding. `retention_secondary.py` was rewritten to use RMAN's
own `REPORT OBSOLETE` output as its sole source of truth for deletion
candidates (see the script's own docstring for the full design and
safety model) rather than ever inferring obsolescence from catalog-row
absence again.

## Concurrency: a related, separate real gap, also fixed

While investigating, found that `verify_secondary.sh` held no lock at
all, and `sync_secondary.sh` / `run_backup_job.sh` / ad-hoc
`crosscheck_and_cleanup.rman` invocations each used independent,
non-overlapping lock names — meaning a standalone sync, verify, or
crosscheck could genuinely run concurrently with an in-progress
orchestrated backup job, each touching the same RMAN catalog or
manifest. Added `acquire_pipeline_lock` (`scripts/lib/common.sh`) — one
shared, reentrant lock now held by `run_backup_job.sh` for its whole
lifecycle, and by standalone `sync_secondary.sh`/`verify_secondary.sh`/
`retention_secondary.sh`, plus `crosscheck_and_cleanup.rman` specifically
(the one RMAN operation here that mutates catalog state based on what it
currently sees on disk). Verified for real: a background process holding
the lock caused a concurrent `verify_secondary.sh` invocation to fail
fast with a clear message, rather than silently racing.

## What was not done

Recataloging these 9 pieces into `oracle-free`'s own live catalog was
deliberately **not** done here — it's a direct modification to the
user's actual database's RMAN repository, and after this investigation
the appropriate next step is the user's own explicit decision, not a
unilateral action. The exact commands to do so safely (`CATALOG START
WITH` against `oracle-free`, read-only in the sense that it never
touches a datafile, but a real catalog write) are:

```
# Against oracle-free, as C##BACKUP_OPERATOR AS SYSBACKUP — registers
# metadata only, does not modify any backup piece file:
CATALOG START WITH '/opt/oracle/oracleresilience_backups/primary' NOPROMPT;
```

Recommended, not executed automatically.
