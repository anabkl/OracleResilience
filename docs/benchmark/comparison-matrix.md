# Reference Repository Benchmark

Read-only technical due diligence on the four reference repositories under `~/Desktop/Oracle_Projet/`, performed 2026-12-12. Each was inspected at script/code level (not just README prose) to separate what is demonstrably implemented and evidenced from what is only claimed or templated. This is the record required by General Guidelines §8 ("acknowledge the main resources consulted... avoid reproducing existing projects without meaningful technical contributions").

---

## 1. OracleShieldBackup

**License: MIT**, Copyright (c) 2026 Mitra Boga — permissive, requires retaining copyright/license notice in any reused excerpt.

### Implemented (verified in code)
- Shared Bash framework (`scripts/common.sh`): `set -Eeuo pipefail`, `ERR` trap (`handle_failure`) that logs + writes a run-summary row + fires an alert before exiting; `init_job()` sets up per-run log/output dirs.
- Four real RMAN job scripts driving four `.rman` templates (full/incremental/archive/validate-restore), rendered via literal placeholder substitution (`render_rman_template()`).
- Full-backup template does the right sequence: retention policy, controlfile autobackup, archive log switch, `BACKUP INCREMENTAL LEVEL 0 DATABASE`, archivelog backup, controlfile/SPFILE backup, then crosscheck + delete obsolete/expired.
- `generate_manifest()` writes a real `sha256sum`-based `MANIFEST.sha256` per run.
- S3 archival with SSE/storage-class options, `DRY_RUN` support, SNS/mail alerting.
- `assert_safe_cleanup_path()` refuses destructive cleanup against `/` or `.`.
- Markdown reporting dashboard generated from a TSV run ledger.
- Full crontab wiring (incremental daily, full weekly, archive every 4h, validation daily, cleanup/report).

### Missing / claim vs. reality gap
- "Restore validation" is **permanently `RESTORE ... VALIDATE`-only** — never an actual restore/open/verify. The code explicitly rejects any other `RESTORE_TEST_MODE` value and defers a real drill to a doc that's never automated.
- No committed run evidence anywhere (only `.gitkeep` placeholders) — no proof the Docker demo was ever executed end-to-end.
- No concurrency lock (`flock`/PID file) — overlapping cron runs are not guarded against.
- Zero CDB/PDB awareness despite the Docker demo running Oracle Free (mandatorily multitenant).

### Strengths
Disciplined Bash engineering (fail-fast, structured logging, ledger-based reporting, defensive cleanup guard). Clean 3-way separation: framework / RMAN templates / orchestration — worth copying as a pattern (not as code). SHA-256 manifest generation at backup time is a real, useful primitive.

### Weaknesses
`ORACLE_HOME` defaults to 19c while the runnable demo is Oracle Free 23ai/26ai — config and demo environment target different major versions and are never reconciled. `RMAN_TARGET="/"` everywhere → OS-authenticated, SYSDBA-equivalent connection always; no least-privilege backup account.

### Security
`docker-compose.yml`/`.env.example` hardcode a demo password `OracleShield_123` (documented as demo-only, but still a plaintext default pattern). No TLS/wallet discussion for remote RMAN targets. `S3_BUCKET`/`ALERT_EMAIL` defaults are clearly placeholder — good hygiene there.

### Compatibility
Generic Oracle Linux assumptions; 19c-oriented defaults vs. a 23ai/26ai-only demo; no CDB/PDB logic in backup/restore despite the mandatory-multitenant target.

---

## 2. oracle-dba-operations-lab

**No LICENSE file** — default copyright applies; no explicit reuse grant. Patterns can be studied/learned from; do not copy code verbatim without asking the repo owner.

### Implemented (verified, and evidenced with 19 numbered screenshots)
- Real least-privilege design: `retail_monitor` (`CREATE SESSION` + `SELECT_CATALOG_ROLE`, no table access) and `retail_readonly` (`SELECT`-only role on 5 tables) — both proven by a negative-test script expecting `ORA-41900`/`ORA-00942` on unauthorized DML/visibility.
- Real Next.js + `node-oracledb` dashboard connecting as `monitor`/`app` accounts (never SYSDBA), per-query error isolation, real `v$instance`, `v$sgainfo`, `dba_data_files/dba_free_space`, `v$backup_set` queries.
- A genuinely executed, evidenced drill: ARCHIVELOG on, RMAN full backup (7-day recovery window, controlfile autobackup), datafile intentionally destroyed, `RESTORE DATAFILE`/`RECOVER DATAFILE`/bring-online, verified with **zero data loss including a row inserted after the backup** — tied to 19 screenshots.
- A hard-won, documented correctness fact absent elsewhere: `v$rman_backup_job_details` returns nothing when connected to a PDB — the dashboard correctly falls back to `v$backup_set`.

### Missing / explicitly flagged by the repo itself as not done
- Own README checklist marks "blocking session / tablespace full" scripts as written-but-**not executed**; RAC/ASM/Data Guard/GoldenGate/Exadata are explicitly "study notes, not hands-on experience... none of these were built in this lab."
- **No PITR anywhere** — the datafile-loss runbook explicitly lists PITR as out of scope.
- Zero automation: every step is manual `docker exec`/`sqlplus`/RMAN; no cron, no retention automation, no offsite copy, no alerting, no manifest/checksum verification.

### Strengths
The most honest and best-evidenced of the four — every README claim ties to a specific screenshot, with explicit "not yet done" callouts rather than aspirational scope. Correct, idiomatic least-privilege account separation, proven with negative tests. **The only one of the four that gets CDB/PDB semantics unambiguously right in practice**, not just in a comment.

### Weaknesses
No automation, retention, offsite copy, alerting, or scheduling at all — it is a manual lab, not an operational system.

### Security
Passwords are never committed — SQL*Plus substitution variables supplied interactively at runtime (`&mon_pw`), `.env.local` gitignored. Genuinely good pattern worth adopting.

### Compatibility
Explicitly targets Oracle AI Database 26ai Free (23.26.3), instance `FREE`, PDB `FREEPDB1` — correctly differentiates CDB-only vs PDB-visible views, the clearest CDB/PDB handling of the four (confined to monitoring, not backup/restore automation).

---

## 3. Oracle-Pulse

**No LICENSE file; `package.json` declares `"ISC"` with no license text backing it** — README states "Developed by Silas Silva for C&S Sistemas" with no open-source grant. Treat as **all rights reserved**: study patterns only, do not copy code.

### Implemented (most feature-complete of the four)
- Token-based auth with scrypt-salted hashes, `crypto.timingSafeEqual` constant-time comparisons (password *and* username, to avoid leaking account existence via timing), server-side token revocation.
- Hand-rolled CSP/`X-Frame-Options` middleware + rate limiter.
- Real cross-platform remote RMAN/SQL*Plus execution over SSH (Linux/Windows), with OS-specific quirks documented from real trial and error.
- Credential discipline: SYS password never passed as a CLI arg (avoids `ps`/Task Manager exposure) — piped via stdin; all logged output passed through a `scrubSecrets()` masker (regex-based, including inside `user/password@alias` strings).
- Real SQL-injection defenses for admin actions: datafile/tablespace names validated against the **live** data dictionary, not trusted from client input; path validator blocks quotes/semicolons/control chars and enforces prefix + `.DBF` suffix.
- A genuine autonomous FRA-protection daemon: usage/fill-rate projection, tiered escalation (`backup-archivelog → grow → dump → force-delete`) with per-action cooldowns and failure quarantine.
- A real recovery-plan engine: instance-state-aware steps, a commented PITR clause, and — notably — **the plan is hashed and re-verified against current state immediately before execution**, so a stale/tampered reviewed plan can't silently run against a changed system.
- Append-only JSON-line audit log with rotation; a full demo mode substituting mock data; 17 unit/integration test files including security-hardening and SSH host-key tests.

### Missing / gap
- **Zero CDB/PDB handling anywhere** (`grep` across `src/` returns nothing) — a meaningful functional gap for any modern Oracle target.
- No independent backup-integrity checksum/manifest concept — relies entirely on RMAN's own crosscheck/validate.
- No closed-loop post-recovery verification (no automated row-count/checksum comparison pre/post recovery).
- Not self-contained with Oracle: designed to reach an **externally managed** instance via SSH, not to stand up its own Dockerized Oracle — a structural mismatch with OracleResilience's Docker-first design.

### Strengths
By far the most mature security engineering of the four: timing-safe auth, credential-never-in-argv discipline, secret-scrubbing logs, SSH host-key TOFU pinning, plan-hash re-validation before executing recovery actions. The FRA auto-protection daemon is a genuinely original, well-built piece of reliability engineering worth studying closely (not copying — license is unclear).

### Weaknesses / security issues
`DB_SYS_PASSWORD` lives in plaintext `.env` on the panel host (acknowledged in comments, mitigated only by file permissions). **The monitoring/dashboard DB pool connects as SYS with `oracledb.SYSDBA` privilege** for routine queries — the opposite of least privilege, and the opposite of `oracle-dba-operations-lab`'s design. HTTP is the default transport unless TLS is explicitly configured — code itself documents that password and session token then travel in plaintext.

### Compatibility
Oracle Client 19.3-era paths, generic `DB_SERVICE=orcl`, Windows/installer-oriented (Inno Setup, PowerShell) — a style mismatch for a Linux-container-first project.

---

## 4. oracle-rman-scripts

**License: MIT**, Copyright (c) 2026 Usen Usen — permissive, same terms as OracleShieldBackup.

### Implemented (as documentation/templates — the critical caveat below)
- Ten well-structured, well-commented RMAN/SQL*Plus scripts covering full/archivelog/controlfile/SPFILE backup, crosscheck, delete-obsolete, validate, restore-controlfile, recover-database (full + PITR branch), duplicate-database, and a dictionary-based report script.
- Technically correct, idiomatic RMAN syntax throughout — retention policy, controlfile autobackup, `INCREMENTAL LEVEL 0/1 ... PLUS ARCHIVELOG ... DELETE INPUT`, crosscheck/delete, `SET DBID` + `RESTORE CONTROLFILE FROM AUTOBACKUP`, a correct full-vs-PITR branch, both active and backup-based `DUPLICATE DATABASE`.
- `validate_database.sql` correctly separates `BACKUP VALIDATE CHECK LOGICAL` from `RESTORE DATABASE VALIDATE`, then queries `v$database_block_corruption` — a genuinely correct pattern worth emulating (re-implemented independently, given the ambiguity below).

### Critical finding — the largest claim-vs-reality gap of all four repos
**None of this was ever run against a live database.** The repo's own `PROOF_OF_WORK_SECTION.md` states outright: *"A backup strategy is a claim. A recovery is the proof... All screenshots are fully sanitized and fictional. `ORADEMO`, `DBID 1234567890`,... and all values are illustrative demo data created for this portfolio."* There is no Docker setup, no config file, no wrapper script, and no actual Oracle connection anywhere — 100% documentation-as-artifact, despite README language marketing it as "a tested, repeatable RMAN strategy."

### Strengths
The best-written, most pedagogically clear RMAN reference material of the four — each script explains *why* a clause exists, and scripts cross-reference each other. Good security hygiene by omission (headers state "no hostnames/IPs/SIDs/credentials," honored throughout). The only one of the four to even name `SYSBACKUP` in prose (though never used in any script) and the most CDB-aware single comment ("for a CDB this backs up the whole container (root + all PDBs)") — correct, but never exercised.

### Weaknesses
Entirely static, non-parameterized; no automation, scheduling, logging infrastructure, or locking. "Proof of work" is fabricated — must not be cited as evidence of anything actually executed.

### Security / Compatibility
No credentials present by design, but also no privilege separation engineering (`SYSBACKUP` named once, never used — everything implicitly SYSDBA via `target /`). Headers claim broad compatibility (11g/12c/19c/21c, single-instance and RAC) — untested in-repo.

---

## Opportunities for OracleResilience (synthesis — where this project makes an original contribution)

Eight gaps recur consistently across all four repos. OracleResilience is designed specifically to close them, not to re-implement any one repo:

1. **Real, evidenced PITR.** None of the four actually execute one: OracleShieldBackup's restore path is permanently validate-only; oracle-dba-operations-lab explicitly lists PITR as not covered; Oracle-Pulse has a PITR code path but no evidenced live run; oracle-rman-scripts' PITR branch's "proof" is fabricated. OracleResilience's Scenario C is a real `UNTIL TIME`/`UNTIL SCN` recovery against the Dockerized Oracle Free CDB/PDB, with before/after evidence.
2. **Independent backup-integrity verification as a mandatory pre-restore gate.** OracleShieldBackup generates a SHA-256 manifest but never re-checks it before restore; the other three have no manifest concept at all. OracleResilience verifies the manifest hash before every restore and fails fast on mismatch, layered on top of RMAN's own crosscheck/validate.
3. **Measured RPO/RTO across repeated drills, not policy targets or single elapsed-time readouts.** All four state retention/recovery-window *policy* or report RMAN's own per-job `elapsed_seconds`; none times a full incident-to-verified-recovery interval or computes an actual lost-transaction count. OracleResilience's measurement framework does this with timestamped unique transaction markers.
4. **Consistent CDB/PDB-aware backup AND recovery**, not just monitoring. Only oracle-dba-operations-lab gets CDB/PDB right, and only for monitoring. OracleResilience handles `ALTER SESSION SET CONTAINER` / PDB-level recovery / correct view selection by CDB vs PDB context throughout the backup and recovery layers, not only the dashboard.
5. **Least-privilege backup execution — SYSBACKUP, not SYSDBA/SYS.** `SYSBACKUP` is named exactly once across all four repos and used in zero scripts; OracleShieldBackup and oracle-rman-scripts use OS-authenticated SYSDBA; Oracle-Pulse's monitoring pool explicitly connects as SYS/SYSDBA. OracleResilience combines oracle-dba-operations-lab's least-privilege philosophy with real backup automation, using SYSBACKUP for RMAN and a SELECT_CATALOG_ROLE-only account for monitoring.
6. **A Python/FastAPI orchestration layer** — absent from all four (Bash-only, SQL+Next.js, Node/Express, and static SQL/RMAN templates respectively). This is also the professor's specified tool choice for this project.
7. **Committed, reproducible evidence of real runs, extended to repeated/trended drills**, not a single screenshot set (oracle-dba-operations-lab) or fabricated transcripts (oracle-rman-scripts).
8. **Concurrency-safe scheduled jobs.** No repo implements a lock against overlapping backup/validate/cleanup runs; OracleResilience's automation engine includes file-based locking from the start.

### License compliance summary for OracleResilience

- OracleShieldBackup and oracle-rman-scripts are MIT — any verbatim excerpt reused must retain their copyright notice; patterns can otherwise be freely adapted.
- oracle-dba-operations-lab has no LICENSE — treat as no reuse grant; only patterns/ideas studied, no code copied.
- Oracle-Pulse has no real license (unbacked `"ISC"` claim) — treat as all rights reserved; patterns studied and credited here, no code copied.
- No code from any of the four repos has been copied into OracleResilience as of this writing; this document is the acknowledgment required by General Guidelines §8.
