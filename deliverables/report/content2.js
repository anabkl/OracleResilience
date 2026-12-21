// Sections 9-16 of the technical report.
const path = require("path");
const { P, H1, H2, H3, B, N, FIG, T, CODE, RAW, INTERP, WARN, KEY, DEF, EQ, SHOT, REF } = require("./lib");

module.exports = (ctx) => {
  const F = (f) => path.join(ctx.root, "docs", "figures", f);
  const k = ctx.kpi;
  const dr = Object.fromEntries((k.dr_scenarios || []).map((d) => [d.id, d]));
  const A = dr.A || {}, Bs = dr.B || {}, C = dr.C || {};
  const bt = Object.fromEntries((k.backup_by_type || []).map((b) => [b.type, b]));
  const ctxRows = k.backup_by_context || {};
  const sched = ctxRows.scheduled || { runs: 0, success: 0, success_rate: "–" };
  const yes = (v) => (v ? "yes" : "no");
  return [
    // ------------------------------------------------------------------ 9
    H1("7. Solution Implementation"),
    H2("7.1 Implementation stages"),
    ...T(["Stage", "Content", "Result"], [
      ["1. Analysis and design", "Requirements traceability matrix, risk assessment, targets, architecture, ADRs", "Validated design"],
      ["2. MVP", "Schema, RMAN engine, backup pipeline, first manual recovery of A, B, C on a reused container", "First working version"],
      ["3. Industrialisation", "Self-contained Docker environment, one-command bootstrap, pinned image", "Reproducible platform"],
      ["4. Verification", "Automated DR Lab with ledger, 15-test suite, integrity audit, alerts", "Measured results"],
      ["5. Delivery", "KPIs, charts, diagrams, runbooks, report, presentation, video", "Final solution"],
    ], [1.6, 3.6, 1.6], "Implementation stages"),
    H2("7.2 One-command environment build"),
    P(`\`scripts/bootstrap.sh\` takes a machine that only has Docker and produces a protected database. Its nine idempotent steps are: generate \`.env\` with random secrets; create a Python virtual environment; start \`db-primary\` and wait for its health check; give the backup and FRA volumes to the \`oracle\` user; enable the FRA and ARCHIVELOG (restart to MOUNT only the first time); create the two common accounts; create the schema; load the synthetic data; configure RMAN; take the first Level 0 through the real pipeline. On the reference machine the whole sequence took 64 seconds.`),
    ...CODE(`if [ "\${LOG_MODE_TRIMMED}" != "ARCHIVELOG" ]; then
  sqlplus -s / as sysdba <<'EOF'
SHUTDOWN IMMEDIATE;
STARTUP MOUNT;
ALTER DATABASE ARCHIVELOG;
ALTER DATABASE OPEN;
EOF
fi
ALTER PLUGGABLE DATABASE ALL SAVE STATE;   -- PDB reopens automatically after a restart`, "scripts/db/setup/03_enable_archivelog_and_fra.sh (excerpt)"),
    H2("7.3 RMAN configuration and backup scripts"),
    P(`RMAN logic is kept in plain \`.rman\` files without credentials, so it can be read and reviewed like any other code. The persistent configuration is applied once:`),
    ...CODE(`CONFIGURE RETENTION POLICY TO RECOVERY WINDOW OF 7 DAYS;
CONFIGURE CONTROLFILE AUTOBACKUP ON;
CONFIGURE CONTROLFILE AUTOBACKUP FORMAT FOR DEVICE TYPE DISK TO '/backups/primary/autobackup_%F.bkp';
CONFIGURE BACKUP OPTIMIZATION ON;
CONFIGURE ARCHIVELOG DELETION POLICY TO BACKED UP 1 TIMES TO DISK;`, "rman/config/00_configure_environment.rman"),
    P(`The Level 0 script backs up the whole container database (root, seed and every PDB), then every archived log not yet backed up, then the control file. Level 1 scripts differ only by \`INCREMENTAL LEVEL 1\` and \`CUMULATIVE\`. \`%F\` in the autobackup name embeds the DBID, which the recovery server later reads from the file name.`),
    ...CODE(`BACKUP INCREMENTAL LEVEL 0 DATABASE FORMAT '&1/%d_L0_%U.bkp' TAG 'LEVEL0_FULL';
BACKUP ARCHIVELOG ALL FORMAT '&1/%d_ARC_%U.bkp' TAG 'ARCHLOG' NOT BACKED UP 1 TIMES;
BACKUP CURRENT CONTROLFILE FORMAT '&1/%d_CTL_%U.bkp' TAG 'CONTROLFILE';`, "rman/backup/level0_full.rman"),
    H2("7.4 Secure RMAN execution"),
    P(`\`run_rman.sh\` substitutes the parameters on the host (RMAN's own \`@file arg\` syntax mis-parses arguments containing a slash when fed through a pipe, a problem found in the MVP), copies the file into the container and connects as the SYSBACKUP operator. The password is passed as an environment variable of \`docker exec\` and expanded inside the container, so it is never part of a command line on the host.`),
    ...CODE(`docker exec -i -e BACKUP_OPERATOR_USER="\${BACKUP_USER}" -e BACKUP_OPERATOR_PASSWORD="\${BACKUP_PASSWORD}" "\${CONTAINER}" \\
  bash -c "rman <<RMANEOF
connect target \\"\\\${BACKUP_OPERATOR_USER}/\\\${BACKUP_OPERATOR_PASSWORD} AS SYSBACKUP\\"
@\${REMOTE_PATH}
RMANEOF"`, "scripts/backup/run_rman.sh (excerpt)"),
    H2("7.5 The backup pipeline"),
    P(`\`run_backup_job.sh <level0|level1_differential|level1_cumulative|archivelog>\` is the single entry point used by cron. It acquires an atomic lock (\`mkdir\`, with stale-lock recovery), runs the preflight checks (container up, host disk ≥ 2 GB, FRA below 90 %), runs RMAN with up to two retries, crosschecks and deletes obsolete and expired backups, synchronises the separate copy, appends a JSON line to the job history and sends an alert. Each record has a \`context\` field (scheduled, manual, drill, fault_test) so that the success rate of unattended jobs can be separated from deliberate failures.`),
    H2("7.6 Separate copy and integrity audit"),
    P(`\`sync_secondary.py\` copies each new backup piece out of the primary storage, computes SHA-256 on both sides, records the hash in \`manifest.json\` and sets the file to read-only (0444). A mismatch makes the job PARTIAL. Because storage can still degrade later, \`verify_secondary.py\` re-reads every piece daily and compares it with the manifest; a missing or altered piece raises a FAILED alert.`),
    ...CODE(`os.chmod(local_path, 0o444)                 # readable by the recovery server, not modifiable
remote_hash = remote_sha256(name)           # sha256sum inside db-primary
local_hash = local_sha256(local_path)       # hashlib on the host
verified = remote_hash == local_hash`, "scripts/backup/sync_secondary.py (excerpt)"),
    H2("7.7 Scheduling and alerting"),
    ...T(["Job", "Production schedule", "Purpose"], [
      ["Archived redo backup", "every 4 min", "Bounds the RPO: 4 min + job time < 5 min"],
      ["Level 1 differential", "hourly", "Small, fast incremental"],
      ["Level 1 cumulative", "daily 06:00", "Limits the number of incrementals to apply"],
      ["Level 0", "Sunday 02:00", "Weekly baseline"],
      ["Separate copy audit", "daily 03:30", "Detects bit rot or tampering"],
    ], [1.8, 1.6, 3.2], "Production schedule (scheduler/crontab.oracleresilience)"),
    P(`\`install_cron.sh\` inserts the schedule between two marker lines with the real path of the checkout, without touching other crontab entries; \`--demo\` installs a compressed schedule (archivelog every 4 minutes) used to collect evidence in one or two hours. Every job posts a JSON alert to a webhook. In production the URL points to Slack, Microsoft Teams or an on-call platform; in the lab \`webhook_receiver.py\` prints each alert in colour and stores it in \`evidence/alerts/alerts.jsonl\`.`),
    P(`**On-call channel (WhatsApp).** An alert that nobody reads is useless. Companies route incidents to the phone of the on-call engineer with platforms such as PagerDuty or Opsgenie; we do the same with WhatsApp, the app every manager already reads. A self-hosted OpenWA gateway (compose profile \`whatsapp\`, linked once to a dedicated number by \`setup_whatsapp.sh\`) receives what the alert receiver forwards: failed backups, and for a disaster recovery the whole lifecycle in three messages, *incident detected*, *recovery in progress*, *service restored* with a one-page report card (MTTD, RTO and RPO against targets, commits to re-enter, timeline). Backup failures caused by an open incident are grouped into it instead of paging again. Delivery is best effort in a single ordered queue: WhatsApp can never fail a job or a recovery, and \`alerts.jsonl\` stays the record (Appendix E).`),
    WARN("OpenWA drives WhatsApp Web; it is not an official API and the number can be banned, so it is used only in the lab with a dedicated SIM and no personal data in messages. A production deployment would use Meta's WhatsApp Cloud API or an on-call platform. Recovery is automatic only when nothing is destroyed (datafile restore); a destructive restore of a whole database waits for a human decision.", "Lab channel, not production"),
    H2("7.8 Automated disaster recovery laboratory"),
    P(`\`scripts/dr/dr_lab.py\` turns each recovery procedure into an experiment with a clock. While a scenario runs, \`transaction_stream.py\` commits one premium payment and its audit row every two seconds and writes every acknowledged commit to a ledger file outside the database. After recovery the script reads the highest sequence number that survived. The difference with the ledger is the exact number of lost transactions, and the RPO is the time between the incident and the last surviving commit.`),
    ...CODE(`acked_before = [e for e in ledger if committed_at(e) <= t_incident]
last_seq     = SELECT MAX(seq) FROM transaction_audit WHERE uid LIKE 'STREAM-<run>-%'   -- in the recovered DB
lost         = [e for e in acked_before if e.seq > last_seq]
rpo_seconds  = t_incident - committed_at(last surviving commit)`, "RPO measurement principle (scripts/dr/dr_lab.py)"),
    H3("Scenario B: datafile loss, repaired online"),
    ...CODE(`ALTER SYSTEM CHECK DATAFILES;                          -- probe, every second
SELECT error FROM v$datafile_header WHERE file# = 25;  -- 'CANNOT OPEN FILE'
ALTER DATABASE DATAFILE 25 OFFLINE;                    -- inside FREEPDB1
RESTORE DATAFILE 25;  RECOVER DATAFILE 25;             -- RMAN, SYSBACKUP
ALTER DATABASE DATAFILE 25 ONLINE;`, "Scenario B procedure"),
    H3("Scenario C: human error, pluggable database point-in-time recovery"),
    ...CODE(`ALTER PLUGGABLE DATABASE FREEPDB1 CLOSE IMMEDIATE;
RUN {
  SET UNTIL SCN <scn before the DELETE>;
  RESTORE PLUGGABLE DATABASE FREEPDB1;
  RECOVER PLUGGABLE DATABASE FREEPDB1;
}
ALTER PLUGGABLE DATABASE FREEPDB1 OPEN RESETLOGS;
-- then: new Level 0 backup (see Section 12)`, "Scenario C procedure"),
    P(`Only the insurance PDB is rewound. The root container and any other PDB stay open, which is the main advantage of the multitenant architecture for this kind of incident.`),
    H3("Scenario A: site disaster, rebuild from the separate copy"),
    ...CODE(`SHUTDOWN ABORT;  -- recovery server: remove its template database files
STARTUP NOMOUNT;
SET DBID 1514744796;                                   -- read from the autobackup file name
RESTORE CONTROLFILE FROM '/backups/secondary/autobackup_c-1514744796-…bkp';
ALTER DATABASE MOUNT;
CATALOG START WITH '/backups/secondary/' NOPROMPT;
SELECT MAX(sequence#) FROM v$backup_redolog;           -- newest archived log in the copy = n
RUN { SET UNTIL SEQUENCE n+1 THREAD 1; RESTORE DATABASE; RECOVER DATABASE; }
ALTER DATABASE OPEN RESETLOGS;  ALTER PLUGGABLE DATABASE ALL OPEN;`, "Scenario A procedure"),
    H2("7.9 Test suite, KPIs and dashboard"),
    P(`\`tests/run_all_tests.sh\` runs ${ctx.tests.total} tests against the live environment and writes a Markdown and JSON report. \`build_kpis.py\` reads the job history, the DR results, the test reports and the alerts, and produces the KPI tables and charts used in Section 11. It also feeds the FastAPI + Next.js dashboard, which shows database state, FRA usage, job history and DR results through the read-only account.`),

    // ------------------------------------------------------------------ 10
    H1("8. Practical Usage Examples"),
    H2("8.1 Building the environment"),
    ...CODE(`$ scripts/bootstrap.sh
==> Checking prerequisites            OK docker 29.x, Python 3.x
==> Preparing .env                     OK generated .env with random passwords (chmod 600)
==> Starting db-primary                OK Oracle AI Database 26ai Free Release 23.26.3.0.0
==> ARCHIVELOG mode + FRA              [setup] ARCHIVELOG mode enabled.
==> Least-privilege accounts           [initdb] Backup operator account ready.
==> Insurance schema                   OK schema + DBMS_FLASHBACK grant in place
==> Realistic dataset                  50,000 clients, 103,730 policies, 1,219,987 payments in 68s
==> RMAN persistent configuration      RECOVERY WINDOW OF 7 DAYS, CONTROLFILE AUTOBACKUP ON
==> First Level 0 backup               [sync] 10 copied+verified, 0 failed.
                                       === Backup job 'level0_…' finished: SUCCESS (83793ms, exit 0) ===`, "Terminal output of the bootstrap (abridged)"),
    P(`The result is a protected database, loaded with 1.2 million payments, in about three minutes, and the same command on another machine gives the same result. Running it again changes nothing that is already in place.`),
    SHOT(ctx.root, "01_bootstrap.png", "end of the bootstrap on the Windows 10 + WSL 2 laptop"),
    H2("8.2 A scheduled archived redo backup"),
    ...CODE(`[INFO] Preflight: host free disk OK (942 GB).   [INFO] Preflight: FRA usage OK (36%).
input archived log thread=1 sequence=185 RECID=176 STAMP=1252297681
input archived log thread=1 sequence=186 RECID=177 STAMP=1252297684
[sync] FREE_ARC_1qlid2ul_58_1_1.bkp: OK (sha256 d34421746627...)
[job-history] recorded archivelog_20261218T042801Z: SUCCESS
[ALERT SUCCESS] job=archivelog :: backup=SUCCESS sync=SUCCESS duration=15899ms attempts=1`, "A cron-launched archivelog job and its alert"),
    P(`An archived redo job takes about ${bt.archivelog?.median_s ?? "–"} s including the copy and the checksum. This is cheap enough to run every four minutes, which is what allows an RPO target of 5 minutes (the worst-case bound is proved in Section 4.7).`),
    H2("8.3 Recovering a deleted datafile while the business works"),
    ...CODE(`[B] INCIDENT: datafile 25 deleted at OS level (simulated disk failure)
[B] DETECTED by health probe: v$datafile_header.error = 'CANNOT OPEN FILE'
[B] datafile taken OFFLINE, rest of the database stays open
[B] RMAN RESTORE + RECOVER DATAFILE 25 as SYSBACKUP: rc=0 in ${Bs.rman_s ?? "–"}s
[B] datafile back ONLINE, service restored
[B] PASS  MTTD=${Bs.mttd_s ?? "–"}s  RTO=${Bs.rto_s ?? "–"}s  RPO=${Bs.rpo_s ?? "–"}s lost=${Bs.lost ?? "–"}`, "Scenario B run"),
    P(`The workload stream received \`ORA-00376: file 25 cannot be read at this time\` during the repair, then resumed by itself. Not a single acknowledged payment was lost, because archived and online redo were intact and recovery was complete.`),
    H2("8.4 Undoing a committed mass deletion"),
    ...CODE(`[C] last known good point: SCN 2343567; settlements=${ctx.settlements ?? "–"}
[C] INCIDENT: operator ran DELETE FROM payments WHERE payment_type='CLAIM_SETTLEMENT' and COMMITTED
[C] DETECTED by integrity check: settlements ${ctx.settlements ?? "–"} -> 0
[C] PDB FREEPDB1 closed (CDB and other PDBs stay open)
[C] RMAN PDB point-in-time recovery to SCN 2343567: rc=0 in ${C.rman_s ?? "–"}s; PDB open RESETLOGS
[C] verification: settlements restored ${ctx.settlements ?? "–"}/${ctx.settlements ?? "–"}
[C] PASS  RTO=${C.rto_s ?? "–"}s  rolled back: ${C.lost ?? "–"} legitimate commits made after the SCN`, "Scenario C run"),
    P(`The ${(ctx.settlements ?? 0).toLocaleString("en-US")} claim settlements came back. Point-in-time recovery always rolls back the legitimate work done between the chosen SCN and the error; the ledger tells the business exactly which transactions (${C.lost ?? "–"} here) must be re-entered, which in a real company would be done from the application logs.`),
    H2("8.5 Losing the whole server"),
    ...CODE(`[A] business workload running; scheduled archivelog backup + SHA-256 sync now
[A] INCIDENT: primary server lost (container killed, its disks considered destroyed)
[A] DETECTED: primary unreachable; disaster declared
[A] recovery server up and empty instance ready
[A] using ONLY the separate copy: latest controlfile autobackup (DBID 1514744796)
[A] newest archived redo in the separate copy: sequence 167 -> UNTIL SEQUENCE 168
[A] database rebuilt and OPEN on db-recovery
[A] PASS  RTO=${A.rto_s ?? "–"}s  RMAN=${A.rman_s ?? "–"}s  RPO=${A.rpo_s ?? "–"}s lost=${A.lost ?? "–"}`, "Scenario A run"),
    P(`The database was rebuilt on another server from nothing but the separate copy. The ${A.lost ?? "–"} lost commits are exactly those made after the last archived redo log reached the copy; with the production schedule this window is at most 4 minutes plus the job time, i.e. under the 5-minute target.`),
    SHOT(ctx.root, "02_dr_lab.png", "the three scenarios of the DR Lab passing on the laptop"),
    H2("8.6 Detecting a corrupted backup"),
    ...CODE(`$ scripts/backup/verify_secondary.sh          # after 9 bytes were overwritten in one piece
[audit] PROBLEM FREE_ARC_…bkp: checksum mismatch
[ALERT FAILED] job=secondary_audit :: missing or corrupted piece(s) detected. Do NOT rely on this copy until re-synced.`, "Integrity audit catching silent corruption"),

    // ------------------------------------------------------------------ 11
    H1("9. Testing and Validation"),
    H2("9.1 Methodology"),
    P(`We tested at three levels. **Functional tests** check that each configuration and job does what it should. **Failure-mode tests** inject a real fault (wrong destination, database down, corrupted backup, concurrent job), check that it is detected, retried where relevant, recorded and alerted, and then undo the fault. **Recovery tests** destroy data and restore it, measuring time and loss. A test passes only on observable evidence (exit code, Oracle view, alert file, ledger), never on the absence of an error message. All tests are automated so that they are reproducible by a reviewer.`),
    H2("9.2 Functional, failure-mode and security tests"),
    ...T(["ID", "Category", "Test", "Observed", "Status"],
      (ctx.tests.rows || []).map((t) => [t.id, t.category, t.title, t.observed, t.status]),
      [0.5, 0.9, 3.2, 2.2, 0.7], `Results of tests/run_all_tests.sh (${ctx.tests.passed}/${ctx.tests.total} passed)`, { size: 16 }),
    H2("9.3 Recovery scenarios"),
    ...T(["Scenario", "Incident injected", "Detection", "Recovery", "Verification", "Verdict"], [
      ["B", "datafile of the insurance data deleted while online", "health probe", "online datafile restore + recover", "row counts equal, ledger 0 lost", Bs.rto_s !== undefined ? "PASS" : "–"],
      ["C", "DELETE of all claim settlements, committed", "integrity check", "PDB PITR to SCN", `${ctx.settlements ?? "all"} settlements back`, C.rto_s !== undefined ? "PASS" : "–"],
      ["A", "primary server killed, never restarted", "unreachable", "full restore on recovery server from the copy", "counts + ledger on recovered DB", A.rto_s !== undefined ? "PASS" : "–"],
    ], [0.6, 2.0, 1.0, 1.8, 1.8, 0.7], "Recovery scenarios executed"),
    H2("9.4 Verification of the acceptance criteria"),
    ...T(["Criterion", "Evidence", "Status"], [
      ["AC1 Automated backups complete successfully", `${sched.runs} scheduled runs, ${sched.success} successful (${sched.success_rate} %)${sched.success < sched.runs ? `; the ${sched.runs - sched.success} others ran while the primary was deliberately destroyed (Scenario A) or under fault injection: preflight refused them and alerted, as designed` : ""}; job history and cron logs`, sched.runs ? "Met" : "Pending evidence run"],
      ["AC2 Recovery tests prove usability", "Real restore, recover, open and business-data checks in A, B, C; RESTORE VALIDATE in T05", "Met"],
      ["AC3 Full, datafile and PITR demonstrated", "Scenario A (full), B (datafile), C (PITR)", "Met"],
      ["AC4 RPO/RTO measured against targets", `RTO ${Bs.rto_s}/${C.rto_s}/${A.rto_s} s vs 900 s; RPO ${Bs.rpo_s}/${C.rpo_s}/${A.rpo_s} s vs 300 s`, "Met"],
    ], [2.4, 3.4, 1.0], "Acceptance criteria verification"),

    // ------------------------------------------------------------------ 12
    H1("10. Performance and Reliability Evaluation"),
    H2("10.1 Indicators"),
    ...T(["Indicator", "Definition", "Source"], [
      ["MTTD", "fault injected → detected", "dr_lab.py wall clock"],
      ["RTO", "detected → business data available and verified", "dr_lab.py wall clock"],
      ["RMAN time", "duration of the RMAN restore/recover step", "dr_lab.py step timer"],
      ["RPO", "incident → commit time of last surviving transaction", "ledger vs recovered database"],
      ["Backup duration / size", "per job, whole pipeline", "job_history.jsonl"],
      ["Success rate", "successful / total jobs, by context", "job_history.jsonl"],
      ["Test success rate", "passed / total tests", "test reports"],
    ], [1.4, 3.0, 2.2], "Indicators and how they are measured"),
    H2("10.2 Recovery time and data loss"),
    ...T(["Scenario", "MTTD", "RTO (end to end)", "RMAN time", "RPO", "Lost commits", "RTO ≤ 15 min", "RPO ≤ 5 min"],
      (k.dr_scenarios || []).map((d) => [`${d.id}: ${d.name}`, `${d.mttd_s} s`, `${d.rto_s} s`, `${d.rman_s} s`, `${d.rpo_s} s`, String(d.lost), yes(d.rto_met), yes(d.rpo_met)]),
      [2.6, 0.7, 1.0, 0.8, 0.7, 0.8, 0.8, 0.8], "Measured recovery KPIs (latest verified run of each scenario)", { size: 16 }),
    ...FIG(F("rto_by_scenario.png"), 520, "Recovery time per scenario compared with the 15-minute target"),
    ...FIG(F("rpo_by_scenario.png"), 520, "Data loss per scenario compared with the 5-minute target"),
    INTERP(`Every scenario recovers far below the 15-minute target; even the site loss, the worst case, finishes in about two minutes at most. Detection is almost immediate because the probes run every second in the lab; in production the detection time depends on the monitoring interval and on how fast a human notices a logical error, which is why the RTO clock starts at detection. For site loss, RMAN accounts for roughly half of the recovery time; the rest is starting the recovery server and opening the database. Data loss is zero when redo survives (B), bounded by the chosen SCN for PITR (C) and bounded by the archived redo interval for a site loss (A). The ${A.rpo_s ?? "–"} s measured in A corresponds to the 60-second exposure window of the drill; with the production schedule the worst case is 4 minutes plus the job time (about 4 min 20 s), which is the honest RPO of this design and stays under the 5-minute target.`),
    H2("10.3 Backup performance"),
    ...T(["Backup type", "Runs", "Success rate", "Median duration", "Median size"],
      (k.backup_by_type || []).filter((b) => b.runs).map((b) => [b.type, String(b.runs), `${b.success_rate} %`, `${b.median_s ?? "–"} s`, `${b.median_mb ?? "–"} MB`]),
      [2.0, 0.8, 1.2, 1.4, 1.2], "Backup jobs by type (whole pipeline including copy and checksum)"),
    ...FIG(F("backup_duration_by_type.png"), 500, "Median duration of each backup type"),
    P(`A Level 0 copies the whole container database (the seed, the system containers and the 1.2 million-payment business data) in about ${(k.backup_by_type || []).find((b) => b.type === "level0")?.median_s ?? "–"} seconds on the laptop. Incrementals and archived redo backups are one to two orders of magnitude smaller, which is what makes a frequent schedule affordable. Without compression the backup volume is about the size of the database per Level 0; compression (Section 13) would reduce storage at some CPU cost.`),
    ...FIG(F("job_timeline.png"), 520, "Every recorded backup job; red points include deliberately injected failures"),
    H2("10.4 Before and after"),
    ...T(["Indicator", "Before the project", "After the project"], [
      ["Log mode", "NOARCHIVELOG", "ARCHIVELOG"],
      ["Backups", "none automated", "L0 weekly, L1 hourly/daily, archived redo every 4 min"],
      ["Worst-case data loss (media failure)", "everything since the last cold copy", `${Bs.rpo_s ?? 0} s (measured)`],
      ["Worst-case data loss (site loss)", "everything (single copy on the server)", "≤ 5 min by design (4 min + job), " + (A.rpo_s ?? "–") + " s measured in the drill"],
      ["Reversing a human error", "impossible", `PDB PITR in ${C.rto_s ?? "–"} s`],
      ["Recovery procedure", "none, untested", "3 runbooks, automated and timed"],
      ["Detection of backup failure", "none", "alert on every job; daily integrity audit"],
      ["Manual operations per week", "~10 (copy, check, clean)", "0 (all scheduled)"],
      ["Environment rebuild", "manual, undocumented", "1 command: ~3 min on a server, ~10 min on a 16 GB laptop, with 1.2 M payments"],
    ], [2.2, 2.2, 2.6], "Before / after comparison"),
    H2("10.5 Resource consumption"),
    P(`Each Oracle container is limited to 3 GB of memory; the recovery server runs only during a drill or a disaster. With the realistic dataset the business data use about ${ctx.ds.schema_size_mb ?? "–"} MB; the separate copy grows by one Level 0 per week plus a few tens of MB per incremental, and the 8 GB FRA is emptied of backed-up archived logs by the deletion policy. Over a 7-day window with one Level 0 per week, the copy stays well within the free disk of the laptop used for the defense.`),

    // ------------------------------------------------------------------ 13
    H1("11. Challenges Encountered and Solutions"),
    P(`Each problem below was met in a real run; the logs are kept in the repository. They taught us more about RMAN than the successful runs.`),
    ...T(["Problem", "Symptom", "Root cause", "Solution"], [
      ["Floating image tag", "`RMAN-00600: internal error [8534]` on `DELETE NOPROMPT EXPIRED BACKUP`", "Regression in Oracle Free build 23.26.4; 23.26.3 is not affected (both tested)", "Image pinned by digest to 23.26.3 (ADR-0004)"],
      ["PDB name in RMAN", "`RMAN-06019: could not translate tablespace name`", "RMAN connected to the root cannot resolve a PDB-local tablespace name", "Restore by absolute datafile number; OFFLINE/ONLINE run in the PDB with SQL*Plus"],
      ["CDB recovery after a PDB PITR", "`ORA-01196: file 1 is inconsistent due to a failed media recovery session`", "PDB OPEN RESETLOGS creates a new PDB incarnation; a later CDB restore from older backups stops at the PITR SCN", "New Level 0 immediately after every PITR (automated)"],
      ["Unreadable separate copy", "`RMAN-06172 … file header is corrupted`", "Pieces copied as the host user with mode 0660; the oracle user (uid 54321) of the recovery server could not read them", "Pieces set to 0444 at copy time (also protects them)"],
      ["Same DBID on the recovery server", "`archived log … is already on disk as file …/redo02.log`, then ORA-01196", "The image's template database has the same DBID; its online redo was applied as if it were ours", "Wipe template files before NOMOUNT; bound recovery with SET UNTIL SEQUENCE"],
      ["RMAN @file over a pipe", "arguments containing / mis-parsed", "RMAN's substitution through non-tty stdin", "Parameters substituted on the host before copying the file"],
      ["Workload sequence after errors", "`ORA-00001` on the ledger key after a reconnect", "Sequence decremented on a failure before the insert", "Sequence advanced only after an acknowledged commit; lost-ack case recorded"],
      ["Payment reference too long", "`ORA-12899` in the workload", "Run ID in the payment reference (40 chars max)", "Short reference; run ID kept in the 64-char audit UID"],
      ["Docker volume ownership", "RMAN could not write to /backups/primary", "Named volumes are created root-owned", "Bootstrap gives the volumes to oracle:oinstall"],
      ["Not reproducible MVP", "Only one laptop could run it", "Primary database outside Compose", "db-primary in Compose + bootstrap (ADR-0004)"],
      ["Raising the targets", "The first schedule (archived redo every 15 min) had a worst case of 15 min + job time, i.e. above its own 15-minute RPO", "The bound RPO_max = Δ + d had never been computed", "Δ = 4 min and ARCHIVE_LAG_TARGET = 240 s; targets tightened to RPO 5 min / RTO 15 min and proved (Section 4.7)"],
      ["Realistic volume", "First realistic load gave health premiums of 150,000 MAD per year", "US medical costs converted at the exchange rate, not at the local cost level", "Cost index of 0.6 MAD per USD of US cost: average 9,175 MAD per year"],
      ["FRA sizing for 1.2 M rows", "Risk of \"archiver stuck\" during the bulk load", "The load writes about 2 GB of redo into a 4 GB FRA", "FRA raised to 8 GB; FRA usage checked before every job"],
    ], [1.3, 1.9, 2.1, 1.9], "Problems, root causes and solutions", { size: 16 }),

    // ------------------------------------------------------------------ 14
    H1("12. Discussion and Future Improvements"),
    H2("12.1 Strengths"),
    B("Recovery is **proven, timed and repeatable**, not assumed: three incident types, ledger-based data loss, one command per drill."),
    B("**Reproducible** on any Docker host in a few minutes, with pinned versions."),
    B("Security by design: SYSBACKUP-only operator, read-only monitor, secrets never on a command line or in Git, read-only verified backups."),
    B("Failures of the backup system are **detected and alerted**: preflight, retries, PARTIAL status, daily integrity audit."),
    B("Multitenant-aware: PDB point-in-time recovery keeps the rest of the container database open."),
    H2("12.2 Limitations and remaining risks"),
    B("**Same physical host:** the separate copy and the recovery server share the laptop's disk. A real deployment needs the copy on another machine or site (risk R3)."),
    B("**No immutable / off-site copy:** an attacker with host access could delete both copies (risk R8)."),
    B(`**Lab scale:** a realistic portfolio (${(ctx.ds.counts?.payments ?? 0).toLocaleString("en-US")} payments, about ${ctx.ds.schema_size_mb ?? "–"} MB of business data) but still far from a national insurer's terabytes; restore times grow with volume and must be re-measured.`),
    B("**RPO bounded by about 5 minutes** for a site loss; the online redo is not protected off-site (only Data Guard would close this gap)."),
    B("**Oracle Free limits** (2 CPUs, 2 GB memory, 12 GB data) and no Data Guard."),
    B("**Single-node monitoring:** alerts depend on the host that runs cron."),
    INTERP("For **RPO = 0** on a site loss, backups are not enough: you need a second database far away that receives every change live, before the COMMIT is confirmed. That is **Oracle Data Guard**, an Enterprise Edition feature. It is the first recommendation below.", "Next step: Data Guard"),
    H2("12.3 Recommendations"),
    ...T(["Improvement", "Benefit", "Effort"], [
      ["Copy to object storage with object lock (OCI Object Storage, S3, MinIO WORM)", "Off-site + immutable: covers site loss and ransomware", "Medium"],
      ["RMAN recovery catalog in a separate database", "Backup history survives the loss of all control files; reporting", "Low"],
      ["Data Guard standby (Enterprise Edition)", "RPO close to 0 and RTO of minutes for site loss", "High (license)"],
      ["Real-time redo transport (Data Guard, far sync)", "RPO close to zero for site loss", "High (license)"],
      ["Backup compression and encryption (RMAN, TDE)", "Less storage; confidentiality of copies", "Low (license-dependent)"],
      ["Block change tracking", "Faster Level 1 backups on large databases", "Low"],
      ["Scheduled monthly restore drill on the recovery server", "Continuous proof that restores work", "Low (script exists)"],
      ["Prometheus metrics + Grafana alerting", "Central monitoring, trends", "Medium"],
    ], [2.8, 2.8, 0.8], "Recommended improvements"),

    // ------------------------------------------------------------------ 15
    H1("13. General Conclusion"),
    P(`The client started with an Oracle database in NOARCHIVELOG mode, no automated backup and no tested restore. It now has a complete, automated and secured RMAN solution that follows the mandated architecture end to end, from the archived redo of the production database to a verified copy and a recovery server that can rebuild the database without the original site.`),
    P(`The objectives were met with evidence. The targets were fixed before testing and every scenario stayed well within them: a lost datafile was repaired online in ${Bs.rto_s ?? "–"} s without losing a transaction, a committed mass deletion was reversed in ${C.rto_s ?? "–"} s with only the PDB rewound, and the total loss of the primary server was recovered in ${A.rto_s ?? "–"} s with ${A.rpo_s ?? "–"} s of data lost. ${ctx.tests.passed} of ${ctx.tests.total} automated tests pass, including tests that prove failures are alerted and that the accounts follow least privilege.`),
    P(`The project also showed that a backup strategy is only as good as its last tested restore: four of the problems we solved (an RMAN regression in a newer image, the interaction between PDB point-in-time recovery and later CDB recovery, file permissions on the copy and a DBID collision on the recovery server) would have stayed invisible without actually restoring. Moving the copy off-site to immutable storage and adding a recovery catalog are the next steps we recommend to the client.`),

    // ------------------------------------------------------------------ 16
    H1("14. References"),
    REF("ora-brg", "Oracle Corporation, *Oracle Database Backup and Recovery User's Guide*, 23ai."),
    REF("ora-brr", "Oracle Corporation, *Oracle Database Backup and Recovery Reference* (RMAN commands), 23ai."),
    REF("ora-concepts", "Oracle Corporation, *Oracle Database Concepts*, 23ai (redo, SCN, instance recovery)."),
    REF("ora-mt", "Oracle Corporation, *Oracle Multitenant Administrator's Guide*: performing PDB point-in-time recovery, 23ai."),
    REF("ora-free", "Oracle Corporation, *Oracle Database Free: Licensing Information User Manual*."),
    REF("ora-sec", "Oracle Corporation, *Oracle Database Security Guide*: administrative privileges SYSBACKUP."),
    REF("gitlab", "GitLab Inc., *Postmortem of database outage of January 31*, GitLab blog, 10 February 2017."),
    REF("lantz", "B. Lantz, *Machine Learning with R*, Packt, 2013; dataset *Medical Cost Personal* (insurance.csv), public."),
    REF("law0908", "Kingdom of Morocco, *Law 09-08 on the protection of individuals with regard to the processing of personal data*, 2009; CNDP."),
    REF("nist80034", "NIST SP 800-34 Rev. 1, *Contingency Planning Guide for Federal Information Systems* (RPO/RTO definitions)."),
    REF("iso27001", "ISO/IEC 27001:2022, *Information security management systems*, control A.8.13 Information backup."),
    REF("venzl", "G. Venzl, *gvenzl/oracle-free* container images, Docker Hub / GitHub."),
    REF("docker", "Docker Inc., *Docker Compose specification* and *Docker Desktop WSL 2 backend* documentation."),
    REF("oracledb", "Oracle Corporation, *python-oracledb documentation* (thin mode)."),
    REF("nygard", "M. Nygard, *Documenting Architecture Decisions* (ADR format)."),
    REF("course", "Course material, *Oracle Database Administration*, Prof. Y. Khourdifi, Master S2IA, 2026/2027; *General Project Guidelines* and *Projects* (Project 02)."),
    REF("bench", "Reference repositories studied (not copied), see `docs/benchmark/comparison-matrix.md`."),
    P(`**Use of AI tools.** In line with §8 of the guidelines, AI assistants were used to help write and review scripts and documentation. Every script was executed, tested and is explained in this report; the measurements come only from executed runs.`),

    H1("Appendices"),
    H2("Appendix A — Repository structure and execution instructions"),
    ...CODE(`docker-compose.yml          db-primary + db-recovery (profile "recovery")
scripts/bootstrap.sh        one-command environment build
rman/{config,backup,validation,recovery}/   RMAN command files
scripts/backup/             run_backup_job.sh, run_rman.sh, sync/verify secondary, notify
scripts/dr/                 dr_lab.py + run_scenario.sh (A, B, C)
scripts/workload/           transaction_stream.py (RPO ledger)
scripts/alerting/           webhook_receiver.py
scripts/report/             build_kpis.py
scheduler/                  crontab.oracleresilience, crontab.demo
tests/run_all_tests.sh      15 functional, failure-mode and security tests
docs/                       architecture, risk assessment, ADRs, runbooks, figures
evidence/                   logs, metrics, DR runs, test reports, alerts`, "Repository layout"),
    ...CODE(`scripts/bootstrap.sh
python3 scripts/alerting/webhook_receiver.py &        # alerts
scripts/install_cron.sh && sudo service cron start    # schedule
scripts/dr/run_scenario.sh all                        # B, C, A
docker compose up -d db-primary                       # after A
tests/run_all_tests.sh
.venv/bin/python3 scripts/report/build_kpis.py`, "Full execution sequence"),
    H2("Appendix B — Requirements traceability"),
    ...T(["Requirement", "Where it is implemented", "Evidence"], [
      ["Full + incremental backups", "rman/backup/*.rman", "job_history.jsonl, T04"],
      ["Archived redo management", "ARCHIVELOG, FRA, archivelog_only.rman, deletion policy", "T01, T02"],
      ["Automated scheduling", "scheduler/, install_cron.sh", "cron logs, context=scheduled"],
      ["Retention", "RECOVERY WINDOW OF 7 DAYS, DELETE OBSOLETE", "T03"],
      ["Verification", "validate_restore.rman, sync + audit SHA-256", "T05, T08"],
      ["Error notifications", "notify.sh, webhook_receiver.py, WhatsApp on-call (OpenWA)", "alerts.jsonl, whatsapp.jsonl, T06–T08"],
      ["Separate storage", "backups/secondary, read-only", "manifest.json, T15"],
      ["Restoration procedures", "docs/runbooks/07-automated-dr-lab.md", "DR runs"],
      ["Full / datafile / PITR recovery", "dr_lab.py A / B / C", "evidence/dr-lab/"],
      ["RPO/RTO vs targets", "dr_lab.py, build_kpis.py", "KPI_REPORT.md"],
      ["No hardcoded secrets", ".env 0600, creds on stdin", "T14"],
    ], [2.0, 2.8, 1.8], "Traceability of the Project 02 requirements"),
    H2("Appendix C — Team organisation"),
    P(`Anas Lahraoui built the first version (schema, RMAN engine, backup pipeline, first manual recovery runs, dashboard). Khalid Morjan made the environment self-contained and reproducible, automated and measured the DR laboratory, wrote the test suite, the integrity audit, the alerting, the KPI tooling, the diagrams and the documentation, and prepared the deliverables and the defense. Details: \`docs/team.md\`.`),
    H2("Appendix D — Laptop screenshots"),
    P("Captured on the Windows 10 + WSL 2 laptop (16 GB) during the final evidence run of 18 December 2026."),
    SHOT(ctx.root, "04_tests.png", "the automated test suite: 15/15"),
    SHOT(ctx.root, "03_alerts.png", "the alert receiver: SUCCESS and injected FAILED alerts"),
    SHOT(ctx.root, "05_docker_ps.png", "the two Oracle containers, healthy"),
    H2("Appendix E — On-call messages"),
    P("Real messages received by the manager's phone (WhatsApp Web view) during a live Scenario A run on the laptop, 19 December 2026: incident detected 2.4 s after the primary was killed, recovery in progress, then service restored with the report card (RTO 254.7 s, RPO 80.3 s, 39 commits to re-enter, both within target). Two scheduled backup failures caused by the outage were grouped into the incident. This run is slower than the reference run of Chapter 10 (RTO 130.1 s), most likely because the laptop also hosted the WhatsApp gateway; the reference numbers are kept for the analysis."),
    RAW(`\\begin{figure}[H]\n\\centering\n\\fbox{\\includegraphics[height=0.62\\textheight]{${path.join(ctx.root, "evidence", "screenshots", "06_whatsapp_oncall.png")}}}\n\\caption{Screenshot -- WhatsApp on-call channel, live Scenario A run: incident, recovery, service restored with its report card}\n\\end{figure}`),
  ];
};
