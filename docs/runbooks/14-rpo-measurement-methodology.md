# 14 — RPO measurement methodology (real, numerical)

Replaces an earlier, incorrect shortcut: `evidence/metrics/dr_lab_results.json`
previously had `"rpo_measured_minutes": 15` — which was simply the
**target** (15 minutes, from `docs/architecture/rpo-rto-targets.md`)
copied into the field meant to hold a **measurement**. An independent
technical review correctly flagged this: "a 15-minute schedule alone
does not guarantee a 15-minute RPO" — nothing was actually measured.

## What "RPO" means here, precisely

RPO is the maximum amount of committed-transaction time that could be
lost in a disaster. For this project, a transaction is "protected" once
a backup exists that contains it — which, given
`rman/backup/archivelog_only.rman` forces `ALTER SYSTEM ARCHIVE LOG
CURRENT` before every archivelog backup, means: as soon as the next
archivelog job completes successfully after that transaction committed.
So RPO = the real gap between "transaction commits" and "the next
successful archivelog job finishes" — maximized over every transaction,
i.e. bounded by the real gap between **consecutive successful archivelog
completions**.

## Two real numbers, measured by `scripts/data/measure_rpo.py`

**1. Marker-to-protected latency (concrete, single-transaction, measured
every time this script runs):**
- Inserts one precisely-timestamped, precisely-SCN'd transaction
  (`scripts/data/insert_marker.py` — the same instrument the three DR
  Lab scenarios use to prove exact data-loss boundaries).
- Immediately runs a real `archivelog` job
  (`scripts/backup/run_backup_job.sh archivelog`).
- Reads that job's own real completion timestamp from
  `evidence/metrics/job_history.jsonl` (never estimated).
- Reports marker-commit-to-job-completion latency. Measured on
  2026-12-15: **~8-9 seconds**, repeatably.

**2. Scheduling-gap statistics (from real job_history.jsonl, two
flavors):**
- `all_runs_gap_stats_seconds`: gaps between every successful
  archivelog completion ever recorded, including ad-hoc manual runs
  during development. **Not the system's RPO** — dominated entirely by
  how sporadically this project happened to be tested (observed max gap
  on 2026-12-15: ~57.7 hours, simply because nobody ran an archivelog
  job for that long while developing other things). Reported for
  transparency, explicitly labeled as not meaningful on its own.
- `cron_only_gap_stats_seconds`: the same statistic, filtered to only
  completions where the job's environment set `OR_TRIGGERED_BY=cron`
  (set once, for every job line, in
  `scheduler/crontab.oracleresilience`; recorded by
  `scripts/backup/record_job_history.py`). **This is the real answer**
  to "what RPO does the live, unattended schedule actually achieve" —
  it already reflects any real failed job, retry, or scheduling drift,
  because it's computed from when things actually finished, not from
  what the schedule file says should happen. Needs Cron actually
  installed and running for a while first (two real completions
  minimum) — see `docs/runbooks/07-cron-validation.md`. Until then it's
  correctly `null`, not a guess.

`worst_case_rpo_minutes` is only ever set from the cron-only statistic,
never from the all-runs one — the single field most likely to get
read out of context, so it's the one guarded most strictly against
reporting a misleading number.

## Re-running this measurement

```bash
scripts/data/measure_rpo.sh
```

Writes `evidence/metrics/rpo_measurement.json`, served live by
`GET /api/dr-lab/scenarios` (merged in by `backend/app/routers/dr_lab.py`)
and rendered on the DR Lab dashboard page. Safe to run repeatedly — each
run adds one more real marker transaction and one more real archivelog
job, exactly like running the backup engine normally would.

## What this does not yet answer

The secondary-copy completion time is not a separate addend here: each
`run_backup_job.sh` call already performs the primary backup *and* the
secondary sync within the one measured job duration, so "protected" as
measured here already means "on both primary and secondary," not just
primary. If a future change ever decoupled sync into an independently
scheduled job, this methodology would need to add that job's own
completion lag on top — noted here so it isn't silently missed later.
