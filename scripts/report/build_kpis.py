#!/usr/bin/env python3
"""OracleResilience — turns raw evidence into KPIs, tables and charts.

Inputs (all produced by real runs, nothing typed by hand):
  evidence/metrics/job_history.jsonl   every backup job (cron or manual)
  evidence/metrics/dr_results.jsonl    every DR Lab scenario run
  evidence/tests/test_report_*.json    test suite runs
  evidence/alerts/alerts.jsonl         every alert delivered

Outputs:
  evidence/metrics/kpi_summary.json    machine-readable KPIs
  evidence/metrics/KPI_REPORT.md       tables for the report / README
  evidence/metrics/dr_lab_results.json latest result per scenario (dashboard feed)
  docs/figures/*.png                   charts for the report and slides

Usage: .venv/bin/python3 scripts/report/build_kpis.py
"""
import glob
import json
import os
import statistics
from collections import Counter, defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
M = os.path.join(ROOT, "evidence", "metrics")
FIG = os.path.join(ROOT, "docs", "figures")


def _env_file_value(key, default):
    """Shell env first, then the project's .env (so the script works without `source .env`)."""
    if key in os.environ:
        return os.environ[key]
    try:
        with open(os.path.join(ROOT, ".env")) as fh:
            for line in fh:
                if line.strip().startswith(key + "="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        pass
    return default


RTO_T = int(_env_file_value("RTO_TARGET_MINUTES", "15")) * 60
RPO_T = int(_env_file_value("RPO_TARGET_MINUTES", "5")) * 60

NAVY, TEAL, CORAL, GREY, GREEN = "#1F3A5F", "#2A9D8F", "#E76F51", "#8D99AE", "#2E7D32"
SCEN = {"B_datafile_loss": ("B", "Datafile loss (media failure)"),
        "C_pitr_human_error": ("C", "Human error: PDB point-in-time recovery"),
        "A_site_disaster": ("A", "Site disaster: rebuild from separate copy")}


def jsonl(path):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [json.loads(x) for x in f if x.strip()]


def main():
    jobs = jsonl(os.path.join(M, "job_history.jsonl"))
    drs = jsonl(os.path.join(M, "dr_results.jsonl"))
    alerts = jsonl(os.path.join(ROOT, "evidence", "alerts", "alerts.jsonl"))
    alerts = [a for a in alerts if a.get("status")]  # drop empty reachability probes
    tests = sorted(glob.glob(os.path.join(ROOT, "evidence", "tests", "test_report_*.json")))
    last_tests = json.load(open(tests[-1])) if tests else []

    # ---- backup KPIs
    by_type = defaultdict(list)
    for j in jobs:
        by_type[j["job_type"]].append(j)
    backup_rows = []
    for t in ["level0", "level1_cumulative", "level1_differential", "archivelog"]:
        rows = by_type.get(t, [])
        ok = [r for r in rows if r["overall_status"] == "SUCCESS"]
        durs = [r["duration_ms"] / 1000 for r in ok]
        sizes = [r.get("backup_bytes_added", 0) / 1e6 for r in ok]
        backup_rows.append({"type": t, "runs": len(rows), "success": len(ok),
                            "success_rate": round(100 * len(ok) / len(rows), 1) if rows else None,
                            "median_s": round(statistics.median(durs), 1) if durs else None,
                            "max_s": round(max(durs), 1) if durs else None,
                            "median_mb": round(statistics.median(sizes), 1) if sizes else None})
    status_count = Counter(j["overall_status"] for j in jobs)
    ctx = defaultdict(Counter)
    for j in jobs:
        ctx[j.get("context", "manual")][j["overall_status"]] += 1
    context_rows = {c: {"runs": sum(v.values()), "success": v.get("SUCCESS", 0),
                        "success_rate": round(100 * v.get("SUCCESS", 0) / sum(v.values()), 1)}
                    for c, v in ctx.items()}

    # ---- DR KPIs: latest successful run per scenario + all runs
    latest = {}
    for d in drs:
        key = d["scenario"]
        if d.get("verified"):
            latest[key] = d
    dr_rows = []
    for key in ["B_datafile_loss", "C_pitr_human_error", "A_site_disaster"]:
        d = latest.get(key)
        if not d:
            continue
        runs = [x for x in drs if x["scenario"] == key]
        dr_rows.append({"id": SCEN[key][0], "name": SCEN[key][1], "runs": len(runs),
                        "passed": sum(1 for x in runs if x.get("verified")),
                        "mttd_s": d["mttd_seconds"], "rto_s": d["rto_seconds"], "rman_s": d["rman_seconds"],
                        "rpo_s": d["rpo"]["rpo_seconds"], "lost": d["rpo"]["lost_commits"],
                        "rto_met": d.get("rto_met"), "rpo_met": d.get("rpo_met"), "run_id": d["run_id"]})

    summary = {"backup_jobs_total": len(jobs), "backup_status": dict(status_count),
               "backup_success_rate_pct": round(100 * status_count.get("SUCCESS", 0) / len(jobs), 1) if jobs else None,
               "backup_by_type": backup_rows, "backup_by_context": context_rows, "dr_scenarios": dr_rows,
               "alerts_delivered": len(alerts), "alerts_by_status": dict(Counter(a.get("status") for a in alerts)),
               "tests_last_run": {"total": len(last_tests), "passed": sum(1 for t in last_tests if t["status"] == "PASS")},
               "targets": {"rto_seconds": RTO_T, "rpo_seconds": RPO_T}}
    json.dump(summary, open(os.path.join(M, "kpi_summary.json"), "w"), indent=2)

    # ---- dashboard feed (format read by backend/app/routers/dr_lab.py)
    json.dump({"executed_at": max((d["t_incident"] for d in latest.values()), default=None),
               "target": "db-primary (B, C) and db-recovery from the separate copy (A)",
               "rto_target_minutes": RTO_T // 60, "rpo_target_minutes": RPO_T // 60,
               "scenarios": [{"id": r["id"], "name": r["name"], "procedure": latest[k]["recovery"],
                              "rto_seconds": r["rto_s"], "within_rto_target": r["rto_met"],
                              "data_loss": f"{r['lost']} committed transaction(s), RPO {r['rpo_s']} s",
                              "finding": f"MTTD {r['mttd_s']} s, RMAN {r['rman_s']} s",
                              "evidence_log": f"evidence/dr-lab/{r['run_id']}/"}
                             for k, r in zip([k for k in SCEN if k in latest], dr_rows)]},
              open(os.path.join(M, "dr_lab_results.json"), "w"), indent=2)

    # ---- markdown
    md = ["# Measured KPIs (generated by scripts/report/build_kpis.py)", "",
          f"Targets: RTO <= {RTO_T // 60} min, RPO <= {RPO_T // 60} min.", "",
          "## Disaster recovery scenarios (latest verified run)", "",
          "| Scenario | Runs (pass) | MTTD | RTO end-to-end | RMAN time | RPO | Lost commits | RTO met | RPO met |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in dr_rows:
        md.append(f"| {r['id']}: {r['name']} | {r['runs']} ({r['passed']}) | {r['mttd_s']} s | {r['rto_s']} s | "
                  f"{r['rman_s']} s | {r['rpo_s']} s | {r['lost']} | {'yes' if r['rto_met'] else 'no'} | "
                  f"{'yes' if r['rpo_met'] else 'no'} |")
    md += ["", "## Backup jobs", "",
           f"{len(jobs)} jobs recorded, success rate {summary['backup_success_rate_pct']} % "
           f"({dict(status_count)}). Failed jobs include the deliberate fault-injection tests.", "",
           "| Context | Runs | Success | Success rate |", "|---|---|---|---|"] + [
           f"| {c} | {v['runs']} | {v['success']} | {v['success_rate']} % |" for c, v in sorted(context_rows.items())] + [
           "", "Context: scheduled = cron, manual = operator, drill = DR Lab, fault_test = deliberate fault injection.", "",
           "| Type | Runs | Success | Success rate | Median duration | Max duration | Median size added |",
           "|---|---|---|---|---|---|---|"]
    for b in backup_rows:
        md.append(f"| {b['type']} | {b['runs']} | {b['success']} | {b['success_rate']} % | {b['median_s']} s | "
                  f"{b['max_s']} s | {b['median_mb']} MB |")
    md += ["", f"Alerts delivered: {len(alerts)} {dict(Counter(a.get('status') for a in alerts))}.",
           f"Last test run: {summary['tests_last_run']['passed']}/{summary['tests_last_run']['total']} passed."]
    open(os.path.join(M, "KPI_REPORT.md"), "w").write("\n".join(md) + "\n")

    # ---- charts
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("[kpi] matplotlib not installed: charts skipped (.venv/bin/pip install matplotlib)")
        print("\n".join(md))
        return
    os.makedirs(FIG, exist_ok=True)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "axes.spines.top": False,
                         "axes.spines.right": False})

    if dr_rows:
        fig, ax = plt.subplots(figsize=(8, 3.6))
        labels = [f"{r['id']}  {r['name'].split(':')[0]}" for r in dr_rows]
        y = range(len(dr_rows))
        ax.barh([i + 0.2 for i in y], [r["rto_s"] for r in dr_rows], 0.38, color=NAVY, label="RTO end-to-end")
        ax.barh([i - 0.2 for i in y], [r["rman_s"] for r in dr_rows], 0.38, color=TEAL, label="RMAN restore + recover")
        for i, r in zip(y, dr_rows):
            ax.text(r["rto_s"] + 0.5, i + 0.2, f"{r['rto_s']} s", va="center", fontsize=10)
        ax.set_yticks(list(y)); ax.set_yticklabels(labels); ax.invert_yaxis()
        ax.set_xlabel(f"seconds (target: {RTO_T} s)")
        ax.set_title(f"Measured recovery time vs {RTO_T // 60}-minute target", loc="left", fontweight="bold")
        ax.legend(frameon=False, loc="lower right")
        fig.tight_layout(); fig.savefig(os.path.join(FIG, "rto_by_scenario.png"), dpi=200); plt.close(fig)

        fig, ax = plt.subplots(figsize=(8, 3.2))
        ax.bar(labels, [r["rpo_s"] for r in dr_rows], color=[GREEN if r["rpo_s"] == 0 else CORAL for r in dr_rows], width=0.5)
        ax.axhline(RPO_T, color=GREY, ls="--"); ax.text(len(dr_rows) - 0.5, RPO_T * 0.95, f"target {RPO_T} s", ha="right", va="top", color=GREY)
        for i, r in enumerate(dr_rows):
            ax.text(i, r["rpo_s"] + RPO_T * 0.02, f"{r['rpo_s']} s\n{r['lost']} txn lost", ha="center", fontsize=10)
        ax.set_ylabel("seconds of data lost"); ax.set_ylim(0, RPO_T * 1.1)
        ax.set_title(f"Measured data loss (RPO) vs {RPO_T // 60}-minute target", loc="left", fontweight="bold")
        fig.tight_layout(); fig.savefig(os.path.join(FIG, "rpo_by_scenario.png"), dpi=200); plt.close(fig)

    ok_rows = [b for b in backup_rows if b["median_s"] is not None]
    if ok_rows:
        fig, ax = plt.subplots(figsize=(8, 3.2))
        ax.bar([b["type"] for b in ok_rows], [b["median_s"] for b in ok_rows], color=NAVY, width=0.5)
        for i, b in enumerate(ok_rows):
            ax.text(i, b["median_s"] + 0.5, f"{b['median_s']} s\n{b['median_mb']} MB", ha="center", fontsize=10)
        ax.set_ylabel("median job duration (s)")
        ax.set_title("Backup job duration by type (full pipeline incl. copy + checksum)", loc="left", fontweight="bold")
        fig.tight_layout(); fig.savefig(os.path.join(FIG, "backup_duration_by_type.png"), dpi=200); plt.close(fig)

    if jobs:
        fig, ax = plt.subplots(figsize=(8, 2.6))
        col = {"SUCCESS": GREEN, "PARTIAL": "#F4A261", "FAILED": CORAL}
        xs = list(range(len(jobs)))
        ax.scatter(xs, [j["duration_ms"] / 1000 for j in jobs], c=[col.get(j["overall_status"], GREY) for j in jobs], s=28)
        ax.set_xlabel("job number (chronological)"); ax.set_ylabel("duration (s)")
        ax.set_title(f"All {len(jobs)} backup jobs: green = success, red = failed (incl. injected faults)",
                     loc="left", fontweight="bold", fontsize=11)
        fig.tight_layout(); fig.savefig(os.path.join(FIG, "job_timeline.png"), dpi=200); plt.close(fig)
    print("\n".join(md))
    print(f"\n[kpi] charts written to {os.path.relpath(FIG, ROOT)}/")


if __name__ == "__main__":
    main()
