# Cron unattended execution — CONFIRMED SUCCESS — 2026-12-20

## What changed

The user granted Full Disk Access to `/usr/sbin/cron` in System Settings
(the exact remediation documented in
`docs/runbooks/19-cron-fda-root-cause-2026-12-20.md`). The very next
scheduled firing after the grant succeeded completely, unattended.

## Run 1 — level1_differential, 14:05 UTC — real, complete, SUCCESS

Watched live via a background monitor (not re-checked after the fact —
the job's full output streamed in as it ran). From
`evidence/logs/cron_level1_differential.log` and
`evidence/metrics/job_history.jsonl`:

```json
{
  "job_id": "level1_differential_20261220T140500Z",
  "job_type": "level1_differential",
  "triggered_by": "cron",
  "overall_status": "SUCCESS",
  "duration_ms": 38615
}
```

The log shows the complete real pipeline, not a partial/simulated run:
preflight checks (container running, disk space, FRA usage) → RMAN
connecting as `C##BACKUP_OPERATOR AS SYSBACKUP` → `BACKUP INCREMENTAL
LEVEL 1 DATABASE` against both the CDB root and `FREEPDB1` (6+6
datafiles) → control file/SPFILE autobackup → `BACKUP ARCHIVELOG ALL` →
`CROSSCHECK BACKUP` (every existing piece crosschecked `AVAILABLE`) →
secondary sync (5 new pieces copied, each SHA-256-verified, 0 failures)
→ job history recorded → clean exit (`exit 0`, 38615 ms).

This is the first time in the project's history that
`job_history.jsonl` has a `triggered_by: "cron"` record that is also
`overall_status: "SUCCESS"` for a run that was genuinely fired by the
OS scheduler while no one was watching a terminal, and it can be proven
distinct from a manual test precisely because `OR_TRIGGERED_BY=cron` is
only set inside the crontab, never when a human runs
`run_backup_job.sh` by hand.

## Status

Real unattended success achieved. See
`docs/runbooks/25-cron-second-success-2026-12-20.md` (or the updated
acceptance matrix) for the second confirmed run required by the
project's own "at least two" standard.
