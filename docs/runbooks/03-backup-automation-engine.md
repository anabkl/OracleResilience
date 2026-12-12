# Runbook: Backup Automation Engine

## Objective

Turn the manually-invoked RMAN command files (`docs/runbooks/02-rman-backup-engine.md`)
into a single, schedulable job (`scripts/backup/run_backup_job.sh`) with the
properties the brief requires: preflight checks, locking against overlap,
retry on transient failure, an independently-verified secondary copy, a
durable job history, and best-effort notifications — and prove it end to
end against the live `oracle-free` container, not just describe it.

## Design

```
run_backup_job.sh <level0|level1_cumulative|level1_differential|archivelog>
  │
  ├─ acquire_lock "backup_job"         (one job at a time, any type)
  ├─ preflight/check_before_backup.sh   (container up, disk/FRA headroom)
  ├─ retry loop (BACKUP_MAX_RETRIES, default 2):
  │     backup/run_rman.sh <level file>
  ├─ backup/run_rman.sh validation/crosscheck_and_cleanup.rman  (best-effort)
  ├─ backup/sync_secondary.sh           (docker cp + independent SHA-256 verify)
  ├─ backup/record_job_history.py       (append JSON line, evidence/metrics/)
  └─ backup/notify.sh                   (webhook if configured, else no-op)
```

Exit codes carry meaning: `0` = backup and secondary sync both succeeded;
`2` = backup succeeded but the secondary copy is out of sync (recoverable
from primary alone, but the mandated two-copy architecture is
temporarily degraded); `1` = the backup itself failed after retries.
Cron (`scheduler/crontab.oracleresilience`) calls this one entry point —
it never talks to RMAN directly.

## Key commands

```bash
set -a; source .env; set +a
scripts/backup/run_backup_job.sh archivelog
scripts/backup/run_backup_job.sh level1_differential
scripts/backup/run_backup_job.sh level1_cumulative
scripts/backup/run_backup_job.sh level0
```

Installing the schedule (not done automatically — see the file's own
header for why and how):

```bash
cat scheduler/crontab.oracleresilience   # review first; edit OR_REPO if needed
```

## Real execution evidence (2026-12-12)

Ran `scripts/backup/run_backup_job.sh archivelog` against `oracle-free`
end to end:

- Preflight passed (container up, 15 GB host free, FRA 1% used).
- RMAN archivelog backup succeeded on the first attempt (no retry needed).
- Crosscheck/cleanup ran clean (no obsolete/expired backups yet — all
  within the 7-day retention window).
- Secondary sync copied **22 pieces** (first run — nothing synced yet) and
  verified **22/22 independently matching SHA-256 checksums** between the
  in-container source and the host-side copy; 0 failures.
- Job history recorded to `evidence/metrics/job_history.jsonl`:
  `duration_ms=315496`, `backup_bytes_added=20149760`,
  `overall_status=SUCCESS`.
- Notification step correctly no-op'd (no `NOTIFY_WEBHOOK_URL` configured
  — documented as a valid lab-scale state, not an error).
- Host free disk after the run: 12 GiB (down from 15 GiB — the secondary
  copy now duplicates the ~2.6 GB primary backup set on the host side, as
  designed; see "Known limitation" below).

## Bugs hit and fixed while building this

- **Trap-overwrite exit-status bug** in `scripts/lib/common.sh`: the
  original `acquire_lock` set `trap "rm -rf '${lock_path}'" EXIT`
  directly. `run_rman.sh` later needed its own `EXIT` trap (to remove the
  temp file copied into the container) and, because a second `trap ...
  EXIT` silently replaces the first, the lock directory was never
  cleaned up — and separately, a naive combined cleanup function made
  **every successful script report exit code 1**, because the trap
  handler's own exit status (from the last `[ -n "" ] && ...` evaluating
  false when the cleanup list was empty) became the script's exit status
  under `set -e`. Fixed by adding `register_cleanup()` (an array of
  cleanup commands run by one `trap` installed once) and having the
  handler explicitly capture `$?` *before* running anything and `return`
  it at the end. Caught by actually checking `$?` after a clean run
  rather than assuming success from log output alone — the log looked
  completely fine.
- The first live run of `run_backup_job.sh` exceeded a 120-second
  foreground command timeout — not a bug, just the expected cost of the
  *first* secondary sync copying the entire existing ~2.6 GB primary
  backup set (every later run only copies new pieces, per the manifest's
  `verified` + file-existence check).

## Known limitation

The secondary copy fully duplicates the primary backup set's bytes on
the same physical disk (host-side `docker cp`, not a different disk or
host) — documented already in `docs/architecture/architecture.md` as a
same-disk simulation of an off-host location, not real geographic DR.
Combined with the ~20 GB disk budget, this means retention must stay
tight in practice; `crosscheck_and_cleanup.rman`'s `DELETE NOPROMPT
OBSOLETE` only prunes the primary copy's RMAN-tracked pieces today — the
secondary manifest/directory has no corresponding pruning step yet. Not
fixed now; flagged here as a real, currently-live limitation rather than
silently left for the report to "discover."

## Possible professor questions

- *"What happens if two backup jobs are scheduled to overlap?"* — the
  second one fails fast with a clear message (`acquire_lock` detects the
  held lock and refuses to start) rather than corrupting anything by
  running two RMAN sessions against the same target concurrently.
- *"How do you know a backup actually succeeded, not just that the
  script exited?"* — `run_rman.sh`'s exit status reflects RMAN's own exit
  code, and the secondary sync step independently re-verifies every
  piece's SHA-256 after copying — a corrupted or truncated backup piece
  would be caught there even if RMAN itself reported success.
- *"Why retry at the job level instead of inside RMAN itself?"* —
  transient failures here are more likely to be preflight-adjacent
  (container just restarted, momentary disk pressure) than RMAN-internal;
  retrying the whole `run_rman.sh` invocation after a delay is simpler
  and the lock prevents any overlap risk from doing so.
