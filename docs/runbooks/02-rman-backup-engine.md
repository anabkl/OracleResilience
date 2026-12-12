# Runbook: RMAN Backup Engine

## Objective

Configure RMAN's persistent settings and prove out the core backup command
files (Level 0, Level 1 cumulative/differential, archivelog-only,
validation, crosscheck/cleanup) against the live `oracle-free` container —
real executed backups, not a plan. Disaster recovery (restore+recover) is
deliberately out of scope here; see `docs/runbooks/03-disaster-recovery-lab.md`
(to be written in Task #10) for that.

## Oracle/RMAN concepts involved

- **CDB-level backup**: RMAN connected as a common user at `CDB$ROOT`
  backs up the whole container database in one operation — `BACKUP DATABASE`
  captures every PDB's datafiles (here: `PDB$SEED` and `FREEPDB1`,
  confirmed by the 3 separate Level 0 backup sets RMAN produced, one per
  container). This is deliberate: it protects the pre-existing coursework
  schemas too, not just the new insurance schema.
- **Retention window vs. obsolete/expired**: `CONFIGURE RETENTION POLICY TO
  RECOVERY WINDOW OF 7 DAYS` doesn't delete anything by itself — it only
  marks backups "obsolete" once they fall outside the window AND a newer
  backup supersedes them. `DELETE NOPROMPT OBSOLETE` is what actually
  removes them, and must be run on a schedule (Task #9).
- **Expired vs. obsolete**: *expired* means RMAN's catalog says a piece
  exists but it's missing from disk (caught by `CROSSCHECK`); *obsolete*
  means it exists but retention policy no longer needs it.
- **Controlfile/SPFILE autobackup**: fires automatically after every backup
  job once `CONFIGURE CONTROLFILE AUTOBACKUP ON` is set — confirmed: three
  separate autobackup pieces were produced from three separate `BACKUP`
  commands in the same session, which is correct RMAN behavior, not a bug.
- **`NOT BACKED UP 1 TIMES`**: used on every archivelog backup so re-running
  the job doesn't re-backup redo that's already safely copied — this is
  what makes frequent archivelog-only runs (the actual RPO-bounding
  mechanism) cheap enough to run every few minutes.

## Key commands

```bash
set -a; source .env; set +a

# One-time: persistent RMAN configuration (retention, autobackup, etc.)
scripts/backup/run_rman.sh rman/config/00_configure_environment.rman \
  "${RECOVERY_WINDOW_DAYS}" "${BACKUP_PRIMARY_PATH}"

# Baseline backup
scripts/backup/run_rman.sh rman/backup/level0_full.rman "${BACKUP_PRIMARY_PATH}"

# Incrementals (run on a schedule once Task #9's cron wiring exists)
scripts/backup/run_rman.sh rman/backup/level1_differential.rman "${BACKUP_PRIMARY_PATH}"
scripts/backup/run_rman.sh rman/backup/level1_cumulative.rman "${BACKUP_PRIMARY_PATH}"
scripts/backup/run_rman.sh rman/backup/archivelog_only.rman "${BACKUP_PRIMARY_PATH}"

# Integrity check (non-destructive — reads backup pieces, writes nothing)
scripts/backup/run_rman.sh rman/validation/validate_restore.rman

# Catalog hygiene — run after every backup job
scripts/backup/run_rman.sh rman/validation/crosscheck_and_cleanup.rman
```

`scripts/backup/run_rman.sh` connects as `C##BACKUP_OPERATOR AS SYSBACKUP`
(never SYSDBA), copies the chosen `.rman` file into the container via
`docker cp` (no bind mounts exist on `oracle-free`), and resolves `&1`/`&2`/…
substitution variables itself before copying — see the script's header
comment for why RMAN's own `@file arg1 arg2` syntax was tried first and
abandoned.

## Common errors and what they mean

- `RMAN-02001: unrecognized punctuation symbol "/"` / `"-"` — RMAN command
  files use `#` for comments, **not** `--` (the SQL*Plus/PL-SQL style).
  Hit this twice while writing these files; fixed by converting every
  comment in `rman/*/*.rman` to `#`.
- Garbled, out-of-order RMAN echo when args were appended to `@file arg1
  arg2` and fed over a piped (non-tty) `docker exec -i` stdin — reliably
  broke on the first argument containing a `/` (a path). Root cause not
  fully isolated (likely a `@`-with-trailing-args parsing quirk specific
  to non-interactive stdin in this RMAN client version); worked around by
  having `run_rman.sh` resolve `&N` substitutions itself via a small Python
  regex pass before copying the file in, rather than relying on RMAN to do
  it. The substituted file is what actually runs, so this is no less
  auditable.
- `RMAN-01009: syntax error: found "all": expecting ... "integer"` on
  `VALIDATE BACKUPSET ALL` — `VALIDATE BACKUPSET` requires explicit backup
  set keys, not `ALL`. Removed; `RESTORE DATABASE VALIDATE` + `RESTORE
  ARCHIVELOG ALL VALIDATE` already give full-backup integrity coverage.
- `RMAN-01009: syntax error: found "failure"` on `LIST FAILURE` — the
  RMAN client in this environment doesn't accept `FAILURE` as a `LIST`
  target (Data Recovery Advisor feature, apparently unavailable here).
  Removed rather than worked around; not required by the brief.

## Evidence preserved

- Real executed output of every command above (see this session's shell
  history / `evidence/logs/` once Task #9 wires up log capture).
- `LIST BACKUP SUMMARY` after each run, showing real backup set keys
  growing (keys 1–21 across one Level 0, two Level 1 cumulative/
  differential pairs, three archivelog backups, and controlfile
  autobackups).
- Disk footprint measured directly inside the container
  (`du -sh $BACKUP_PRIMARY_PATH` → 2.6 GB after the full test sequence)
  and on the host (`df -h /` → 15 GiB free afterward, comfortably inside
  the ~20 GB budget).

## Possible professor questions

- *"Why back up the whole CDB instead of just the PDB with your schema?"*
  — simpler and safer: one consistent RMAN operation protects the
  pre-existing coursework data too, and PDB-level backup/restore (`BACKUP
  PLUGGABLE DATABASE`) is demonstrated separately in the DR Lab's
  datafile-recovery scenario, where isolating one PDB's tablespace is the
  actual point.
- *"What actually bounds your RPO — the Level 0, the Level 1s, or the
  archivelog backups?"* — the archivelog-only backups. A Level 0/1 backup
  only protects data up to when it ran; the gap between "last archivelog
  backed up" and "now" is the real recovery point objective, which is why
  `archivelog_only.rman` is designed to run far more often than the
  datafile incrementals.
- *"Why SYSBACKUP instead of SYSDBA for RMAN?"* — least privilege:
  SYSBACKUP can do every backup/recover operation RMAN needs but cannot,
  e.g., alter other users' data or grant privileges — verified in the
  schema-setup milestone via `v$pwfile_users` (`SYSBACKUP=TRUE,
  SYSDBA=FALSE` for `C##BACKUP_OPERATOR`).
