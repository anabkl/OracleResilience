#!/usr/bin/env python3
"""OracleResilience — generates every architecture diagram from source.

Diagrams are code (Graphviz DOT + matplotlib), so they stay versioned,
reviewable and in sync with the implementation. Output: docs/figures/*.png|svg

Requires: graphviz (`dot`), matplotlib.
Usage: python3 docs/diagrams/make_diagrams.py
"""
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.abspath(os.path.join(HERE, "..", "figures"))
os.makedirs(OUT, exist_ok=True)

NAVY, TEAL, CORAL, SAND, GREY, LIGHT = "#1F3A5F", "#2A9D8F", "#E76F51", "#F4A261", "#8D99AE", "#EEF2F7"
FONT = "DejaVu Sans"
BASE = f'''graph [fontname="{FONT}", fontsize=12, bgcolor="white", pad=0.3, nodesep=0.45, ranksep=0.55];
node [fontname="{FONT}", fontsize=11, shape=box, style="rounded,filled", fillcolor="white", color="{NAVY}", penwidth=1.4];
edge [fontname="{FONT}", fontsize=9.5, color="{NAVY}", penwidth=1.2, arrowsize=0.8];'''


def render(name, dot):
    src = os.path.join(OUT, f"{name}.dot")
    open(src, "w").write(dot)
    for fmt in ("png", "svg"):
        subprocess.run(["dot", f"-T{fmt}", "-Gdpi=200" if fmt == "png" else "-Gdpi=72", src, "-o",
                        os.path.join(OUT, f"{name}.{fmt}")], check=True)
    os.remove(src)
    print(f"[diagrams] {name}.png / .svg")


# 1. Overall system architecture -------------------------------------------------
render("architecture_overview", f'''digraph G {{ {BASE}
rankdir=TB; newrank=true; label=<<b>OracleResilience: backup &amp; recovery architecture</b>>; labelloc=t; fontsize=15;
subgraph cluster_prod {{ label=<<b>Production site</b> (db-primary)>; style="rounded,filled"; fillcolor="{LIGHT}"; color="{NAVY}";
  app [label="Insurance workload\\npolicies · claims · payments", fillcolor="#FFFFFF"];
  db  [label=<<b>Oracle Database Free 23ai</b><br/>CDB FREE · PDB FREEPDB1<br/>ARCHIVELOG mode>, fillcolor="#DCE6F2"];
  redo [label="Online redo → archived redo\\n(Fast Recovery Area, 4 GB)"];
  rman [label=<<b>RMAN engine</b><br/>Level 0 · Level 1 diff/cumul<br/>archivelog · validate · crosscheck>, fillcolor="#D8F0EC", color="{TEAL}"];
  prim [label="PRIMARY backup storage\\n/backups/primary (volume)", shape=cylinder, fillcolor="#FFFFFF"];
  app -> db [label="SQL (insurance_app)"]; db -> redo; db -> rman [label="SYSBACKUP\\n(no SYSDBA)"]; redo -> rman;
  rman -> prim [label="backup sets\\n+ controlfile/SPFILE\\nautobackup"];
}}
subgraph cluster_ops {{ label=<<b>Automation &amp; control</b>>; style="rounded,dashed"; color="{GREY}";
  cron [label="Cron schedule\\nL0 weekly · L1 hourly/daily\\narchivelog every 15 min"];
  job  [label=<<b>run_backup_job.sh</b><br/>preflight · lock · retry<br/>history · notify>];
  alert [label="Alert webhook\\n(Slack/Teams in prod,\\nlocal receiver in lab)", fillcolor="#FDEBE6", color="{CORAL}"];
  cron -> job; job -> alert [label="SUCCESS / PARTIAL / FAILED", color="{CORAL}", fontcolor="{CORAL}"];
}}
subgraph cluster_copy {{ label=<<b>Separate backup copy</b>>; style="rounded,filled"; fillcolor="#FFF6EC"; color="{SAND}";
  sec [label="backups/secondary\\nread-only pieces (0444)\\nmanifest.json (SHA-256)", shape=cylinder, fillcolor="#FFFFFF", color="{SAND}"];
  audit [label="Integrity audit\\n(daily re-hash)", color="{SAND}"];
  audit -> sec [dir=back, style=dashed];
}}
subgraph cluster_dr {{ label=<<b>Recovery site</b> (db-recovery, on demand)>; style="rounded,filled"; fillcolor="#EAF7F4"; color="{TEAL}";
  rec [label=<<b>Oracle recovery instance</b><br/>restore controlfile · catalog<br/>restore · recover · open resetlogs>, fillcolor="#D8F0EC", color="{TEAL}"];
}}
subgraph cluster_rep {{ label=<<b>Verification &amp; reporting</b>>; style="rounded,dashed"; color="{GREY}";
  dr [label="DR Lab (dr_lab.py)\\nMTTD · RTO · RPO ledger"]; kpi [label="KPIs, charts, test report\\nFastAPI + Next.js dashboard"];
  dr -> kpi;
}}
job -> rman [label="runs .rman files", style=dashed, constraint=false];
{{ rank=same; prim; cron; }}
prim -> sec [label="docker cp +\\nSHA-256 verify", color="{SAND}", fontcolor="#9C5A1A", penwidth=1.8];
sec -> rec [label="read-only mount", color="{TEAL}", fontcolor="{TEAL}", penwidth=1.8];
rec -> dr [label="verified business data"];
}}''')

# 2. Deployment diagram -----------------------------------------------------------
render("deployment_docker", f'''digraph G {{ {BASE}
rankdir=TB; label=<<b>Deployment view: one Docker host (Linux / WSL2)</b>>; labelloc=t; fontsize=15;
subgraph cluster_host {{ label=<<b>Host OS</b>: Ubuntu (WSL2) · bash · python3 · cron · git>; style="rounded"; color="{NAVY}";
  subgraph cluster_net {{ label="Docker network: oracleresilience-net"; style="rounded,filled"; fillcolor="{LIGHT}"; color="{GREY}";
    p [label=<<b>db-primary</b><br/>gvenzl/oracle-free (pinned digest)<br/>port 1521 · mem 3 GB · restart unless-stopped>, fillcolor="#DCE6F2"];
    r [label=<<b>db-recovery</b> (profile "recovery")<br/>same image · port 1523 · on demand>, fillcolor="#D8F0EC", color="{TEAL}"];
  }}
  v1 [label="volume\\nprimary_oradata\\n(datafiles, redo, control)", shape=cylinder];
  v2 [label="volume\\nprimary_fra\\n(archived redo)", shape=cylinder];
  v3 [label="volume\\nprimary_backups\\n(RMAN backup sets)", shape=cylinder];
  v4 [label="host folder ./backups/secondary\\n(separate copy, read-only)", shape=cylinder, color="{SAND}"];
  v5 [label="volume\\ndb_recovery_data", shape=cylinder, color="{TEAL}"];
  s [label="scripts/ + rman/ + .env (0600)\\ncron · alert receiver :9099 · tests", shape=note, fillcolor="#FFFFFF"];
  p -> v1; p -> v2; p -> v3; r -> v5; r -> v4 [label="ro mount", color="{TEAL}"];
  s -> p [label="docker exec / sqlplus / rman\\n(credentials on stdin only)", style=dashed];
  s -> v4 [label="sync + SHA-256", style=dashed, color="{SAND}"];
}}
}}''')

# 3. Backup job activity / sequence ------------------------------------------------
render("backup_job_flow", f'''digraph G {{ {BASE}
rankdir=LR; label=<<b>Backup job pipeline (every scheduled run)</b>>; labelloc=t; fontsize=15;
start [label="cron\\ntrigger", shape=circle, fillcolor="{NAVY}", fontcolor="white", width=0.8];
lock [label="1. acquire lock\\n(no overlap)"]; pre [label="2. preflight\\nDB up · disk · FRA < 90 %"];
bk [label="3. RMAN backup\\n(SYSBACKUP)", fillcolor="#D8F0EC", color="{TEAL}"]; retry [label="retry ×2\\n(30 s apart)", shape=diamond, fillcolor="#FFF6EC", color="{SAND}"];
cc [label="4. crosscheck\\ndelete expired/obsolete"]; sy [label="5. copy to separate\\nstorage + SHA-256", color="{SAND}"];
hist [label="6. job history\\n(JSONL)"]; nt [label="7. alert\\nwebhook", fillcolor="#FDEBE6", color="{CORAL}"];
fail [label="FAILED\\nexit 1", shape=box, fillcolor="{CORAL}", fontcolor="white", color="{CORAL}"];
part [label="PARTIAL\\nexit 2", fillcolor="{SAND}", color="{SAND}"]; ok [label="SUCCESS\\nexit 0", fillcolor="#2E7D32", fontcolor="white", color="#2E7D32"];
start -> lock -> pre -> bk -> cc -> sy -> hist -> nt;
pre -> fail [label="check fails", color="{CORAL}", fontcolor="{CORAL}"];
bk -> retry [label="error", color="{CORAL}", fontcolor="{CORAL}"]; retry -> bk [label="again"]; retry -> fail [label="exhausted", color="{CORAL}", fontcolor="{CORAL}"];
nt -> ok; sy -> part [label="checksum\\nmismatch", color="{SAND}", fontcolor="#9C5A1A"];
fail -> hist [style=dashed]; part -> hist [style=dashed];
}}''')

# 4. Recovery decision tree ----------------------------------------------------------
render("recovery_decision", f'''digraph G {{ {BASE}
rankdir=TB; label=<<b>Incident → recovery procedure (runbooks)</b>>; labelloc=t; fontsize=15;
inc [label="Incident detected\\n(probe, alert, user report)", shape=ellipse, fillcolor="{NAVY}", fontcolor="white"];
q1 [label="Is the primary\\nserver available?", shape=diamond, fillcolor="#FFF6EC", color="{SAND}"];
q2 [label="Physical damage\\n(file lost/corrupt)?", shape=diamond, fillcolor="#FFF6EC", color="{SAND}"];
q3 [label="Logical damage\\n(bad DELETE/UPDATE\\ncommitted)?", shape=diamond, fillcolor="#FFF6EC", color="{SAND}"];
A [label=<<b>Scenario A: site disaster</b><br/>start db-recovery · restore controlfile<br/>from separate copy · restore · recover<br/>UNTIL last archived sequence · OPEN RESETLOGS<br/><i>RPO = time since last synced archivelog</i>>, fillcolor="#D8F0EC", color="{TEAL}"];
B [label=<<b>Scenario B: datafile loss</b><br/>datafile OFFLINE · RESTORE DATAFILE n<br/>RECOVER DATAFILE n · ONLINE<br/><i>DB stays open, RPO = 0</i>>, fillcolor="#D8F0EC", color="{TEAL}"];
C [label=<<b>Scenario C: human error</b><br/>find SCN before error · close PDB<br/>RESTORE/RECOVER PLUGGABLE DATABASE<br/>UNTIL SCN · OPEN RESETLOGS · new Level 0<br/><i>CDB stays open, only the PDB rewinds</i>>, fillcolor="#D8F0EC", color="{TEAL}"];
V [label="Verify: row counts, ledger (RPO),\\nbusiness checks · record MTTD/RTO/RPO", shape=box, fillcolor="{LIGHT}"];
inc -> q1; q1 -> A [label="no"]; q1 -> q2 [label="yes"]; q2 -> B [label="yes"]; q2 -> q3 [label="no"]; q3 -> C [label="yes"];
A -> V; B -> V; C -> V;
}}''')

# 5. Backup strategy timeline (matplotlib) ---------------------------------------------
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams.update({"font.family": FONT, "font.size": 10})
fig, ax = plt.subplots(figsize=(10, 2.6))
hours = 7 * 24
ax.set_xlim(0, hours); ax.set_ylim(-0.5, 3.5)
for d in range(7):
    ax.add_patch(plt.Rectangle((d * 24 + 2, 2.7), 1.2, 0.6, color=NAVY) if d == 0 else plt.Rectangle((d * 24 + 6, 1.75), 0.9, 0.5, color=TEAL))
for h in range(hours):
    ax.add_patch(plt.Rectangle((h, 0.9), 0.35, 0.3, color=GREY))
for q in range(hours * 4):
    ax.add_patch(plt.Rectangle((q / 4, 0.0), 0.12, 0.2, color=SAND))
ax.set_yticks([0.1, 1.05, 2.0, 3.0])
ax.set_yticklabels(["Archivelog\n(every 15 min → RPO)", "Level 1 differential\n(hourly)", "Level 1 cumulative\n(daily 06:00)", "Level 0 full\n(Sunday 02:00)"])
ax.set_xticks([d * 24 for d in range(8)]); ax.set_xticklabels(["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
for s in ("top", "right", "left"):
    ax.spines[s].set_visible(False)
ax.set_title("Weekly backup strategy (retention: recovery window of 7 days)", loc="left", fontweight="bold")
fig.tight_layout(); fig.savefig(os.path.join(OUT, "backup_strategy_week.png"), dpi=200)
print("[diagrams] backup_strategy_week.png")
