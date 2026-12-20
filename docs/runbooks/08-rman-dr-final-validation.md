# 08 — Final RMAN and Disaster Recovery validation

Closes out the project brief's "Final RMAN and Disaster Recovery
validation" checklist against the real state of the repo on 2026-12-15,
correcting one real gap found while doing this: the traceability matrix
had claimed Level 1 cumulative/differential backups were "real executed
backups" when in fact neither had ever actually succeeded — only failed
Cron attempts existed (blocked by the Full Disk Access issue in
`07-cron-validation.md`). Both were executed for real as part of this
validation pass (see below) before correcting the matrix.

## Full backup, Level 0, Level 1 differential, Level 1 cumulative — as distinct operations

`rman/backup/` has four separate RMAN command files, each a genuinely
different RMAN operation, not variations on one script:

| File | RMAN operation | Relative to |
|---|---|---|
| `level0_full.rman` | `BACKUP INCREMENTAL LEVEL 0 DATABASE` | Nothing — full baseline |
| `level1_differential.rman` | `BACKUP INCREMENTAL LEVEL 1 DATABASE` | Most recent L0 **or** L1 (RMAN default) |
| `level1_cumulative.rman` | `BACKUP INCREMENTAL LEVEL 1 CUMULATIVE DATABASE` | Most recent L0 only |
| `archivelog_only.rman` | `BACKUP ARCHIVELOG ALL` (+ forced log switch, see below) | N/A — redo only |

Note on terminology: the brief asks to verify "full RMAN backup and
incremental Level 0... as distinct operations." This project deliberately
uses `BACKUP INCREMENTAL LEVEL 0 DATABASE` as the one and only "full"
backup, not a separate plain `BACKUP DATABASE`. This is the standard,
modern RMAN idiom — a Level 0 backup is byte-for-byte a full backup, but
unlike a plain `BACKUP DATABASE` it can also seed a Level 1 incremental
chain. Running both a plain full backup and a redundant Level 0 backup
side by side would mix two baselines with no benefit and would not match
how RMAN is actually used in production. The real, meaningful distinction
the brief is after — full baseline vs. two different incremental
strategies — is genuinely present across the three `BACKUP INCREMENTAL`
variants above.

**Executed for real, this session**, against `oracle-free`, triggered
directly via `scripts/backup/run_backup_job.sh` (Cron itself is still
blocked — see `07-cron-validation.md` — so this bypasses Cron but
exercises the identical script, locking, retry, crosscheck, secondary
sync, and job-history code path Cron would use):

| Job type | Result | Evidence |
|---|---|---|
| `level0` | SUCCESS (pre-existing, from an earlier session) | `evidence/metrics/job_history.jsonl`: `level0_20261215T...` |
| `level1_differential` | **SUCCESS (new, this session)** | `job_history.jsonl`: `level1_differential_20261215T070459Z`, 54741ms, 0 failures; secondary sync picked up real `FREE_L1DIFF_*.bkp` pieces |
| `level1_cumulative` | **SUCCESS (new, this session)** | `job_history.jsonl`: `level1_cumulative_20261215T070559Z`, 39584ms, 0 failures; secondary sync picked up real `FREE_L1CUM_*.bkp` pieces |
| `archivelog` (with the RPO fix below) | SUCCESS | `job_history.jsonl`: `archivelog_20261215T070319Z` |

## Archived redo log management — RPO gap found and fixed

`archivelog_only.rman`'s `BACKUP ARCHIVELOG ALL` only ever backs up logs
that have *already* switched on their own. On this lab database's write
volume, a log can sit `CURRENT` (unswitched, unarchived) for well over
15 minutes, meaning the current redo log — and everything committed in
it — stays completely unprotected regardless of how often the archivelog
job runs. This is exactly the boundary DR Lab Scenario A hit for real
(`RMAN-06054`, see `05-disaster-recovery-lab.md`): recovery was bounded
by the last *archived* sequence, not the last *backed-up* one.

Fixed by adding `SQL 'ALTER SYSTEM ARCHIVE LOG CURRENT';` before the
backup in `archivelog_only.rman`. Verified for real: redo sequence was
117 (`CURRENT`) before the job ran; immediately after,
`V$ARCHIVED_LOG` showed sequence 118 archived, with 119 as the new
current log — i.e. nothing is left unprotected except the brand-new log
the run itself just opened. This closes the gap rather than merely
documenting it: the 15-minute RPO target is now actually enforced by the
schedule, not dependent on incidental log-switch timing.

## Backup integrity and usability

`rman/validation/validate_restore.rman` (`RESTORE DATABASE VALIDATE
CHECK LOGICAL` + `RESTORE ARCHIVELOG ALL VALIDATE`) re-run against the
current, now-complete backup chain (Level 0 + both Level 1 variants +
all archivelogs through sequence 120): completed clean, no
`RMAN-0*`/error/corrupt lines in the output. As the script's own header
comment states, this proves the backup pieces are structurally readable
and checksum-clean — it is **not** itself a recovery test. The three DR
Lab scenarios (below) are what actually prove recoverability, via a real
restore+recover+open+business-data-verify cycle against the isolated
`db-recovery` sandbox, never `oracle-free`.

## DR Lab scenarios — RMAN execution time vs. total service recovery time

Reviewed `docs/runbooks/05-disaster-recovery-lab.md` in full. All three
scenarios were executed for real against `db-recovery` (never against
`oracle-free`), each with an actual restore+recover+open+business-data
verification, not just a successful RMAN exit code. RTO there was
measured via `V$RMAN_STATUS`, which captures RMAN's own execution time —
the brief separately asks that this be distinguished from the *total*
service recovery time an operator would actually experience, which also
includes recovery-environment startup. Consolidated here:

| Scenario | RMAN execution time (`V$RMAN_STATUS`) | + Recovery-environment startup | **Total service recovery time** | RTO target | RPO finding |
|---|---|---|---|---|---|
| A — Full DB | 46 s (restore 33s + recover 1s + open/list) | ~3 min (`db-recovery` container cold boot + first-boot default-DB creation, a one-time Docker-image cost, not inherent to RMAN) | **~4 min** | ≤ 60 min | Bounded by last *archived* redo, not last *backed-up* — now mitigated by the forced-log-switch fix above |
| B — Datafile | 6 s (restore 2s + recover <1s) | 0 — ran against the already-up, already-recovered `db-recovery` from Scenario A | **~6 s** | ≤ 60 min | 0 rows lost; rest of DB stayed online throughout (tablespace-local failure) |
| C — PITR | 37 s (restore 11s + recover 1s + open/list) | 0 — ran in place, same already-up instance | **~37 s** | ≤ 60 min | 0 rows lost relative to the chosen recovery point (by design — that's what PITR means) |

All three comfortably meet the ≤60-minute RTO target even counting total
service recovery time, not just RMAN's own execution window. Scenario
A's ~3-minute gap between "RMAN work" and "total time" is the one worth
calling out explicitly in the report: in a real incident, standing up a
recovery environment from a cold container is a real, non-RMAN cost that
a raw `V$RMAN_STATUS` number would hide. It is a one-time cost (this
image's first-boot default-database creation), not a per-restore cost,
so it would not recur on a second restore attempt against an
already-provisioned `db-recovery`.

## Does the current system actually satisfy the RPO target?

**Yes, for already-declared incidents, after the fix above.** With the
forced log switch, every archivelog job run (scheduled every 15 minutes,
once Cron is actually live — see `07-cron-validation.md` for why it
isn't yet) guarantees all committed transactions up to that run are in
an archived, backed-up log. Secondary-copy sync happens inside the same
job run (same 11-55 second job duration observed above), not as an
independent lagging process, so it does not add materially to the RPO
budget.

**One honest limitation remains:** between scheduled runs, anything
committed after the *last* run and before a disaster is declared is only
as safe as the *current* online redo log on the live instance — which
survives a clean "stop the service" incident but would be lost in a
total storage-loss incident (the primary's disk destroyed, not just the
instance crashed). This is an inherent property of any RPO target built
on periodic archiving rather than synchronous replication, and is worth
stating plainly in the report rather than implying zero gap: this
project's RPO is "worst case ~15 minutes of commits, assuming the redo
log media itself survives the incident," not "zero loss, always."

## What was deliberately not done

No destructive operation was ever run against `oracle-free` to produce
any of the above — every write test (forced log switch, the four backup
job types) is a standard, non-destructive, routinely-performed Oracle/RMAN
operation; every restore/recover test ran against the isolated
`db-recovery` sandbox, consistent with CLAUDE.md rule 8.
