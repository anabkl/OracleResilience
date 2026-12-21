# Cron unattended execution — 2 confirmed successes — 2026-12-20

## Run 2 — archivelog, 14:15 UTC — real, complete, SUCCESS

```json
{
  "job_id": "archivelog_20261220T141500Z",
  "job_type": "archivelog",
  "triggered_by": "cron",
  "overall_status": "SUCCESS",
  "duration_ms": 13516
}
```

Watched live via the same background monitor as Run 1
(`docs/runbooks/24-cron-unattended-success-2026-12-20.md`). Full real
pipeline: preflight (disk 6 GB free, FRA 36%) → `ALTER SYSTEM ARCHIVE
LOG CURRENT` (forces the current online redo log to archive, closing
the RPO gap documented in DR Lab Scenario A) → `BACKUP ARCHIVELOG ALL`
→ control file autobackup → `CROSSCHECK BACKUP` → secondary sync (2
new pieces, SHA-256-verified, 0 failures) → job history recorded →
clean exit (13516 ms, exit 0).

## This satisfies the project's own "at least two" standard

Two genuinely unattended, successful Cron-triggered backup jobs are now
confirmed for real, both observed live as they happened (not
reconstructed from logs after the fact):

1. `level1_differential_20261220T140500Z` — 14:05 UTC
2. `archivelog_20261220T141500Z` — 14:15 UTC

Both show `triggered_by: "cron"` and `overall_status: "SUCCESS"` in
`evidence/metrics/job_history.jsonl`, and both have a complete,
real RMAN log in `evidence/logs/`.

## On the RPO figure specifically

`job_history.jsonl` also contains one older cron-triggered archivelog
success from 2026-12-15 (`archivelog_20261215T140544Z`), whose gap to
today's run spans roughly 5 days — a real timestamp difference, but one
that reflects the period Cron was blocked by Full Disk Access, not the
schedule's actual behavior. Reporting that gap as "the measured RPO"
would be technically real but substantively misleading. A second
archivelog success *today*, after the fix, at the next `:30` boundary
gives a genuinely representative 15-minute gap instead — see
`docs/runbooks/26-cron-rpo-measurement-2026-12-20.md` for that result.
