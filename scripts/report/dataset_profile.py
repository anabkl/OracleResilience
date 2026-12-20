#!/usr/bin/env python3
"""OracleResilience — profile of the realistic dataset, for the report.

Reads the public source file and the loaded database (as the read-only
monitor account would; here the app owner, through .env), and writes:
  evidence/metrics/dataset_profile.json
  docs/figures/dataset_source.png      real risk factors of the public dataset
  docs/figures/dataset_portfolio.png   resulting portfolio in Oracle
Usage: set -a; . ./.env; set +a; .venv/bin/python scripts/report/dataset_profile.py
"""
import csv
import json
import os
import statistics as st

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import oracledb

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
NAVY, TEAL, CORAL, GREY = "#1F3A5F", "#2A9D8F", "#E76F51", "#8D99AE"
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})

rows = list(csv.DictReader(open(os.path.join(ROOT, "data/public/medical_cost_personal.csv"))))
ch = lambda pred: [float(r["charges"]) for r in rows if pred(r)]
src = {
    "profiles": len(rows),
    "mean_charges_usd": round(st.mean(ch(lambda r: True))),
    "mean_charges_smoker": round(st.mean(ch(lambda r: r["smoker"] == "yes"))),
    "mean_charges_non_smoker": round(st.mean(ch(lambda r: r["smoker"] == "no"))),
    "smoker_share_pct": round(100 * sum(r["smoker"] == "yes" for r in rows) / len(rows), 1),
}

conn = oracledb.connect(user=os.environ["APP_SCHEMA_USER"], password=os.environ["APP_SCHEMA_PASSWORD"],
                        dsn=f"localhost:{os.environ.get('ORACLE_HOST_PORT', '1521')}/{os.environ.get('ORACLE_PDB_NAME', 'FREEPDB1')}")
cur = conn.cursor()
q = lambda sql: cur.execute(sql).fetchall()
counts = {t.lower(): q(f"SELECT COUNT(*) FROM {t}")[0][0] for t in ["CLIENTS", "POLICIES", "CLAIMS", "PAYMENTS", "TRANSACTION_AUDIT"]}
counts["settlements"] = q("SELECT COUNT(*) FROM payments WHERE payment_type = 'CLAIM_SETTLEMENT'")[0][0]
by_type = q("SELECT policy_type, COUNT(*), ROUND(AVG(premium_amount)) FROM policies GROUP BY policy_type ORDER BY 2 DESC")
claims = q("SELECT p.policy_type, COUNT(c.claim_id), ROUND(AVG(c.claim_amount)) FROM claims c JOIN policies p ON p.policy_id = c.policy_id GROUP BY p.policy_type ORDER BY 2 DESC")
monthly = q("SELECT TO_CHAR(TRUNC(payment_date,'MM'),'YYYY-MM'), COUNT(*) FROM payments WHERE payment_date < TRUNC(SYSDATE,'MM') GROUP BY TRUNC(payment_date,'MM') ORDER BY 1")
size_mb = None
try:
    size_mb = q("SELECT ROUND(SUM(bytes)/1024/1024) FROM user_segments")[0][0]
except oracledb.DatabaseError:
    pass
conn.close()

prof = {"source": src, "counts": counts, "schema_size_mb": size_mb,
        "policies_by_type": [{"type": t, "count": n, "avg_premium_mad": p} for t, n, p in by_type],
        "claims_by_type": [{"type": t, "count": n, "avg_amount_mad": a} for t, n, a in claims]}
os.makedirs(os.path.join(ROOT, "evidence/metrics"), exist_ok=True)
json.dump(prof, open(os.path.join(ROOT, "evidence/metrics/dataset_profile.json"), "w"), indent=1)

# figure 1: the real risk factors in the public source
fig, ax = plt.subplots(1, 2, figsize=(9, 3.3))
ax[0].hist([ch(lambda r: r["smoker"] == "no"), ch(lambda r: r["smoker"] == "yes")], bins=30, stacked=True,
           color=[TEAL, CORAL], label=["non-smoker", "smoker"])
ax[0].set_xlabel("yearly medical charges (USD)"); ax[0].set_ylabel("insured persons"); ax[0].legend(frameon=False)
ax[0].set_title("Real charges, 1,338 insured persons", fontsize=10, color=NAVY)
for smk, c in [("no", TEAL), ("yes", CORAL)]:
    pts = [(float(r["bmi"]), float(r["charges"])) for r in rows if r["smoker"] == smk]
    ax[1].scatter(*zip(*pts), s=6, alpha=0.5, color=c)
ax[1].axvline(30, color=GREY, ls="--", lw=1); ax[1].text(30.5, 60000, "BMI 30", color=GREY, fontsize=8)
ax[1].set_xlabel("body mass index"); ax[1].set_ylabel("charges (USD)")
ax[1].set_title("Smoking and BMI drive the cost", fontsize=10, color=NAVY)
fig.tight_layout(); fig.savefig(os.path.join(ROOT, "docs/figures/dataset_source.png"), dpi=200); plt.close(fig)

# figure 2: the portfolio loaded in Oracle
fig, ax = plt.subplots(1, 2, figsize=(9, 3.3))
types = [t for t, _, _ in by_type]
ax[0].bar(types, [n for _, n, _ in by_type], color=NAVY)
for i, (_, n, p) in enumerate(by_type):
    ax[0].text(i, n, f"{n:,}\n{p:,.0f} MAD/yr", ha="center", va="bottom", fontsize=7)
ax[0].set_ylabel("policies"); ax[0].set_ylim(0, max(n for _, n, _ in by_type) * 1.3)
ax[0].set_title(f"{counts['policies']:,} policies, average yearly premium", fontsize=10, color=NAVY)
ax[1].plot(range(len(monthly)), [n for _, n in monthly], color=TEAL, lw=2)
ax[1].set_xticks(range(0, len(monthly), 4)); ax[1].set_xticklabels([m for m, _ in monthly][::4], rotation=30, fontsize=7)
ax[1].set_ylabel("payments per month")
ax[1].set_title(f"{counts['payments']:,} payments over 24 months", fontsize=10, color=NAVY)
fig.tight_layout(); fig.savefig(os.path.join(ROOT, "docs/figures/dataset_portfolio.png"), dpi=200); plt.close(fig)
print(json.dumps(prof, indent=1))
