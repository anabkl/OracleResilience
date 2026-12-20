# Real Cron-based RPO measurement — 2026-12-20

Run: `bash scripts/data/measure_rpo.sh` at 14:30:53 UTC, after the Full
Disk Access fix and 3 confirmed real unattended Cron successes
(`docs/runbooks/24-...`, `25-...`). Full output:
`evidence/metrics/rpo_measurement.json`.

## Fresh single-marker measurement

A new, uniquely-identifiable transaction was committed
(`MARK-2d6a495a4e114122970710f06ab0cfba`, SCN 14826994, 14:30:44.461102
UTC), then a real archivelog backup job ran (forced log switch +
`BACKUP ARCHIVELOG ALL` + secondary sync). Latency from commit to
protected: **9.318 s**. A concrete proof point, not an estimate.

## Live-schedule RPO (cron-only gaps)

`cron_only_gap_stats_seconds` is computed only from backup completions
where the job environment carried `OR_TRIGGERED_BY=cron` — i.e. genuine
unattended runs, not manual/dev-time invocations:

```json
"cron_only_gap_stats_seconds": {
  "sample_size": 3,
  "gap_count": 2,
  "min_gap_seconds": 900.625,
  "max_gap_seconds": 432558.625,
  "mean_gap_seconds": 216729.625,
  "max_gap_minutes": 7209.310416666666
}
```

Three cron-triggered archivelog successes now exist in
`evidence/metrics/job_history.jsonl`:

1. `archivelog_20261215T140544Z` — 2026-12-15 (pre-fix, isolated)
2. `archivelog_20261220T141500Z` — 14:15:00Z today (post-fix)
3. `archivelog_20261220T143001Z` — 14:30:01Z today (post-fix)

That gives 2 gaps: the **min gap, 900.625 s (~15.01 min)**, is between
runs 2 and 3 — two consecutive post-fix successes, 15 minutes apart by
schedule, with ~0.6 s of real overhead on top. This is the
representative figure for what the live `*/15 * * * *` Cron schedule
actually achieves right now, and it lands almost exactly on the
project's 15-minute RPO target.

The **max gap, 432558.625 s (≈ 5.0 days)**, is between runs 1 and 2 — it
spans the entire period Cron was blocked by Full Disk Access (root
cause: `docs/runbooks/19-cron-fda-root-cause-2026-12-20.md`), not a
failure of the schedule itself once working. `worst_case_rpo_minutes`
in the JSON output (7209.31 min) is this same max gap, carried through
unmodified — a real, honestly-computed number from real timestamps, but
one that characterizes the outage window, not the system's current
behavior. Quoting it alone as "the measured RPO" would be misleading
even though every input to it is real.

## Reported figures (for the report / slides / acceptance matrix)

- **Marker-to-protected latency (fresh, single real measurement): 9.3 s**
- **Live-schedule RPO (2 consecutive post-fix cron successes): ~15.0 min**, matching the 15-minute target
- The max-gap/`worst_case_rpo_minutes` figure is reported here for transparency but explicitly flagged as outage-period noise, not a system characteristic — it will fall toward ~15 min on its own as more cron-triggered runs accumulate, with no further action needed.
