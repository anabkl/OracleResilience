#!/usr/bin/env python3
"""OracleResilience — real, numerical RPO measurement.

Replaces the earlier `rpo_measured_minutes: 15` figure in
evidence/metrics/dr_lab_results.json, which was just the *target* copied
into the *measured* field — not an actual measurement of anything. An
independent technical review correctly rejected that: "a 15-minute
schedule alone does not guarantee a 15-minute RPO."

Measures two distinct, real numbers and combines them into one honest
worst-case estimate:

1. **Marker-to-protected latency** (concrete, timestamp/SCN-based, this
   run): inserts one precisely-timestamped, precisely-SCN'd transaction
   (scripts/data/insert_marker.py — the same instrument the DR Lab
   scenarios use), then runs a real archivelog job
   (scripts/backup/run_backup_job.sh archivelog, which forces `ALTER
   SYSTEM ARCHIVE LOG CURRENT` first — see rman/backup/archivelog_only.rman
   — so the then-current online redo log, not just already-archived
   logs, is what gets captured). The gap between the marker's committed
   timestamp and the job's completion timestamp (from the real
   job_history.jsonl record this job produces) is the real, measured
   time for one committed transaction to become protected, right now,
   on this machine, under current load.

2. **Real scheduling-gap statistics** (from evidence/metrics/job_history.jsonl):
   the actual gaps between consecutive *successful* archivelog job
   completions that have really happened — not the nominal 15-minute
   cron interval, which says nothing about failed jobs, retries, or
   actual fire-time drift. A failed job between two successes widens the
   real exposure window for every commit in between; this is captured
   directly because the gap is computed from completions, not from the
   schedule file.

Final worst-case RPO = scheduling-gap statistic (interval between
protection events) that already measures real-world irregularity.
Marker latency is reported alongside as the concrete, single-transaction
proof point — not added on top, since it already happens *inside* one of
the gaps counted in (2), not after it.

Usage: scripts/data/measure_rpo.sh
(loads .env first, same convention as every other scripts/data/* tool)
"""
import json
import os
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HISTORY_PATH = os.path.join(ROOT, "evidence", "metrics", "job_history.jsonl")
OUTPUT_PATH = os.path.join(ROOT, "evidence", "metrics", "rpo_measurement.json")


def load_archivelog_successes() -> list[dict]:
    if not os.path.exists(HISTORY_PATH):
        return []
    records = []
    with open(HISTORY_PATH) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if rec.get("job_type") == "archivelog" and rec.get("overall_status") == "SUCCESS":
                records.append(rec)
    records.sort(key=lambda r: r["end_ms"])
    return records


def scheduling_gap_stats(records: list[dict], label: str) -> dict:
    if len(records) < 2:
        return {
            "sample_size": len(records),
            "note": f"Fewer than 2 successful {label} archivelog completions in "
                    "job_history.jsonl — not enough real history yet for a scheduling-gap "
                    "statistic.",
        }
    gaps_ms = [records[i + 1]["end_ms"] - records[i]["end_ms"] for i in range(len(records) - 1)]
    return {
        "sample_size": len(records),
        "gap_count": len(gaps_ms),
        "min_gap_seconds": min(gaps_ms) / 1000,
        "max_gap_seconds": max(gaps_ms) / 1000,
        "mean_gap_seconds": sum(gaps_ms) / len(gaps_ms) / 1000,
        "max_gap_minutes": max(gaps_ms) / 1000 / 60,
    }


def run(cmd: list[str]) -> str:
    result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} exited {result.returncode}: {result.stderr}")
    return result.stdout


def main() -> int:
    print("[rpo] inserting a precisely-timestamped marker transaction...")
    marker_out = run(["scripts/data/insert_marker.sh", "RPO measurement marker"])
    marker = json.loads(marker_out.strip().splitlines()[-1])
    marker_committed_ms = int(time.time() * 1000)  # insert_marker.sh returns after commit
    print(f"[rpo] marker committed: {marker}")

    print("[rpo] running a real archivelog backup job (forces a log switch first)...")
    before_ms = int(time.time() * 1000)
    run(["scripts/backup/run_backup_job.sh", "archivelog"])

    records = load_archivelog_successes()
    this_job = next((r for r in reversed(records) if r["start_ms"] >= before_ms), None)
    if this_job is None:
        print("[rpo] FAILING CLOSED — could not find the job_history.jsonl record for the "
              "archivelog run just triggered. Refusing to report a fabricated latency.",
              file=sys.stderr)
        return 1

    marker_latency_seconds = (this_job["end_ms"] - marker_committed_ms) / 1000
    all_stats = scheduling_gap_stats(records, "all")
    cron_records = [r for r in records if r.get("triggered_by") == "cron"]
    cron_stats = scheduling_gap_stats(cron_records, "cron-triggered")

    result = {
        "measured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "marker": marker,
        "marker_to_protected_latency_seconds": marker_latency_seconds,
        "marker_measurement_note": "Time from this single real transaction's commit to the "
            "completion of the real archivelog job (forced log switch + backup + secondary "
            "sync, scripts/backup/run_backup_job.sh) that captured it. A concrete, "
            "single-instance proof point, not a statistical estimate.",
        "all_runs_gap_stats_seconds": all_stats,
        "all_runs_gap_note": "Gaps between EVERY successful archivelog completion recorded "
            "so far, including manual/on-demand runs during development — dominated by how "
            "this project was tested, not by what cron would actually achieve live. Do not "
            "read this as 'the system's RPO' — see cron_only_gap_stats_seconds instead.",
        "cron_only_gap_stats_seconds": cron_stats,
        "cron_only_gap_note": "Gaps between successful archivelog completions where the job "
            "environment set OR_TRIGGERED_BY=cron (scheduler/crontab.oracleresilience) — the "
            "only number that actually answers 'what RPO does the live, unattended schedule "
            "achieve', including any real failed-job or scheduling-delay effects. Needs cron "
            "actually installed and running for a while first (docs/runbooks/07-cron-validation.md) "
            "— until then this has too small a sample to mean anything, reported honestly as such "
            "rather than papered over with the all-runs number.",
        "worst_case_rpo_minutes": (
            round(cron_stats["max_gap_minutes"], 2) if "max_gap_minutes" in cron_stats else None
        ),
        "worst_case_rpo_note": "Set only from cron_only_gap_stats_seconds, never from "
            "all_runs_gap_stats_seconds — null until cron has been live long enough to produce "
            "at least 2 real unattended completions.",
    }

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, "w") as f:
        json.dump(result, f, indent=2)

    print(f"[rpo] marker-to-protected latency: {marker_latency_seconds:.1f}s")
    print(f"[rpo] all-runs gap stats: {json.dumps(all_stats, indent=2)}")
    print(f"[rpo] cron-only gap stats: {json.dumps(cron_stats, indent=2)}")
    print(f"[rpo] written to {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
