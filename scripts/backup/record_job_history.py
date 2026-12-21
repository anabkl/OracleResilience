#!/usr/bin/env python3
"""OracleResilience — appends one JSON-lines record per backup job run to
evidence/metrics/job_history.jsonl. This is the durable job history the
brief requires (duration, size, success/failure) and the raw data source
for the dashboard's Backup Management section once it's built — real
numbers from real runs, never placeholders.
"""
import argparse
import json
import os
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HISTORY_PATH = os.path.join(ROOT, "evidence", "metrics", "job_history.jsonl")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--job-id", required=True)
    p.add_argument("--job-type", required=True)
    p.add_argument("--backup-status", required=True)
    p.add_argument("--sync-status", required=True)
    p.add_argument("--overall-status", required=True)
    p.add_argument("--start-ms", type=int, required=True)
    p.add_argument("--end-ms", type=int, required=True)
    p.add_argument("--duration-ms", type=int, required=True)
    p.add_argument("--attempts", type=int, required=True)
    p.add_argument("--backup-bytes-added", type=int, default=None)
    args = p.parse_args()

    record = {
        "job_id": args.job_id,
        "job_type": args.job_type,
        # "cron" when the crontab schedule (scheduler/crontab.oracleresilience)
        # sets OR_TRIGGERED_BY=cron before invoking the job; "manual" by
        # default — the only way to actually distinguish a real unattended
        # scheduled run from someone invoking run_backup_job.sh by hand (the
        # brief requires verifying at least one of the former specifically).
        "triggered_by": os.environ.get("OR_TRIGGERED_BY", "manual"),
        "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "start_ms": args.start_ms,
        "end_ms": args.end_ms,
        "duration_ms": args.duration_ms,
        "attempts": args.attempts,
        "backup_status": args.backup_status,
        "sync_status": args.sync_status,
        "overall_status": args.overall_status,
        "backup_bytes_added": args.backup_bytes_added,
        # scheduled (cron) | manual | drill (DR Lab) | fault_test (tests/)
        "context": os.environ.get("OR_JOB_CONTEXT", "manual"),
    }

    os.makedirs(os.path.dirname(HISTORY_PATH), exist_ok=True)
    with open(HISTORY_PATH, "a") as f:
        f.write(json.dumps(record) + "\n")

    print(f"[job-history] recorded {args.job_id}: {args.overall_status}")


if __name__ == "__main__":
    main()
