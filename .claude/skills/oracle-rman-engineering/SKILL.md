---
name: oracle-rman-engineering
description: Write, review, or debug RMAN command files and the ARCHIVELOG/FRA configuration backing OracleResilience's backup engine. Use when creating or editing anything under rman/, configuring ARCHIVELOG mode, Fast Recovery Area sizing, backup/restore/recover/validate/crosscheck commands, controlfile/SPFILE autobackup, or retention policy.
---

# Oracle RMAN Engineering for OracleResilience

RMAN is the real backup/recovery engine for this project (per the professor's mandatory architecture) — never substitute Data Pump or filesystem/volume snapshots, and never treat `RESTORE VALIDATE` as equivalent to an actual restore+recover.

## Separation of concerns (enforced convention)

- `rman/backup/*.rman` — pure RMAN syntax: `BACKUP ... DATABASE`, `BACKUP INCREMENTAL LEVEL 0|1`, `BACKUP ARCHIVELOG ALL`, controlfile/SPFILE autobackup config. No shell/Python logic inside these files.
- `rman/validation/*.rman` — `RESTORE VALIDATE`, `VALIDATE BACKUPSET`, `CROSSCHECK`, `LIST`/`REPORT` commands.
- `rman/recovery/*.rman` — `RESTORE DATABASE/TABLESPACE/DATAFILE`, `RECOVER DATABASE ... UNTIL TIME/SCN`, `RECOVER DATAFILE`.
- `rman/config/*.rman` — one-time/idempotent `CONFIGURE` statements (retention policy, autobackup, channel/device config, controlfile autobackup format).
- Bash/Python in `scripts/` and `scheduler/` only ever *calls* these files (`rman target / cmdfile=...`) and parses their exit codes/log output — it never embeds RMAN syntax inline.

## Core configuration checklist

1. **ARCHIVELOG mode**: verify with `SELECT log_mode FROM v$database;` — must be `ARCHIVELOG`, not `NOARCHIVELOG`. Enabling it requires mounting (not opening) the instance: `SHUTDOWN IMMEDIATE; STARTUP MOUNT; ALTER DATABASE ARCHIVELOG; ALTER DATABASE OPEN;`.
2. **Fast Recovery Area**: size it against the ~20 GB disk budget documented in `docs/architecture/environment.md` — don't let `db_recovery_file_dest_size` exceed what's actually free. Monitor `V$RECOVERY_FILE_DEST` for usage.
3. **Retention policy**: `CONFIGURE RETENTION POLICY TO RECOVERY WINDOW OF 7 DAYS` (matches `docs/architecture/rpo-rto-targets.md`) — justify any change there, not just in code.
4. **Controlfile/SPFILE autobackup**: `CONFIGURE CONTROLFILE AUTOBACKUP ON` — required so a controlfile loss scenario is recoverable without a separate manual step.
5. **Compression**: use only where licensed for Oracle Free's edition features — verify before enabling `CONFIGURE COMPRESSION ALGORITHM`.
6. Distinguish full backups (`BACKUP DATABASE` without incremental clause, or `BACKUP INCREMENTAL LEVEL 0` which is a valid Level 0 base) from Level 1 differential (default) vs Level 1 cumulative (`CUMULATIVE` keyword) — the report must describe this distinction accurately, since it's explicitly called out as a requirement.

## CDB/PDB scope discipline

Oracle Database Free is multitenant by default. Before writing any backup/recovery command, be explicit about whether the operation targets the CDB root, a specific PDB, or a datafile within a PDB — this must be stated and justified in each DR Lab scenario's runbook, per the brief's explicit instruction to document CDB/PDB/datafile level and why.

## Safety

- Every destructive command (simulating file loss, `RMAN DELETE`, forced `RESTORE`) must target the isolated `db-recovery` container, confirmed by connection string/SID before execution — never the live, reused `oracle-free` container (see ADR-0003).
- Capture RMAN log output in full to `evidence/logs/` for every executed command, success or failure — a failed RMAN run is itself evidence, not something to discard and retry silently.
- When unsure of an Oracle Free edition limitation (e.g. feature not licensed/available), verify against official Oracle documentation rather than assuming parity with Enterprise Edition.
