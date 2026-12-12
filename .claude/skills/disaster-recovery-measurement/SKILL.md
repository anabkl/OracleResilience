---
name: disaster-recovery-measurement
description: Design or run the three mandatory DR Lab scenarios (Full Database Recovery, Datafile Recovery, Point-in-Time Recovery) and measure real RPO/RTO/data-loss against the targets in docs/architecture/rpo-rto-targets.md. Use whenever simulating a failure, executing a recovery, or computing/reporting RPO, RTO, or recovered/lost transaction counts.
---

# Disaster Recovery Scenarios & Measurement

Three scenarios are mandatory (Project 02 acceptance criteria AC-2/AC-3) and must each be *actually executed* in the isolated `db-recovery` container, never merely planned or simulated with `RESTORE VALIDATE`.

## Scenario A — Full Database Recovery
1. Verified backup exists (crosscheck clean).
2. Record baseline state: row counts / latest transaction marker per table, current SCN, timestamp.
3. Simulate loss of database files **in `db-recovery` only**.
4. `RESTORE DATABASE` + `RECOVER DATABASE` + `ALTER DATABASE OPEN` (or `RESETLOGS` if required — document why).
5. Verify business data against the baseline.
6. Measure: RTO = (time database opened & verified) − (time incident "declared"/recovery started). RPO = gap between last recoverable committed transaction and baseline.
7. Save: RMAN logs, before/after row counts, timing, to `evidence/logs/` and `evidence/metrics/`.

## Scenario B — Datafile Recovery
1. Create a dedicated test tablespace + datafile (don't reuse SYSTEM/UNDO for this).
2. Backup, verify, then generate *additional* committed transactions after the backup (to have something at risk).
3. Simulate loss of that one datafile; capture the actual Oracle error (e.g. ORA-01116/ORA-01157) as evidence.
4. `RESTORE DATAFILE n` + `RECOVER DATAFILE n` (datafile stays offline until recovered, then brought online) — no full database outage needed; note this explicitly as the point of datafile-level recovery.
5. Verify the additional transactions are present (if they predate the datafile loss and were captured in logs) and measure RPO/RTO as above.

## Scenario C — Point-in-Time Recovery (PITR)
1. Verified backup, then generate identifiable committed transactions with timestamp/SCN markers.
2. Capture a specific recovery target timestamp or SCN *before* a later destructive event.
3. Simulate an accidental committed `DELETE` after that point.
4. `RECOVER DATABASE UNTIL TIME '...'` or `UNTIL SCN ...` (document whether this is CDB-level, PDB-level `RECOVER PLUGGABLE DATABASE ... UNTIL`, or datafile-level, and justify the choice — Oracle Free is multitenant by default).
5. Verify: deleted rows are back; verify which *later* transactions (after the recovery target, including the delete itself) are correctly and intentionally absent — PITR is a deliberate undo-to-a-point, not a "recover everything" operation.
6. Measure recovery duration and the observed data loss (count of excluded later transactions) — this is PITR's RPO, inherent in design, so it must be reported as such and not confused with an unwanted failure.

## Measurement discipline

- Use the synthetic data generator's timestamped, uniquely-identifiable transaction markers (see `scripts/` / data generator) to compute exact lost/recovered counts — never estimate.
- RTO clock: start = recovery decision/incident declared; stop = database open AND business data independently verified (query-level check against known markers), not merely "RMAN said SUCCESS".
- Export every scenario's metrics to JSON and CSV under `evidence/metrics/`, and compare against `docs/architecture/rpo-rto-targets.md` explicitly — state whether the target was met, and if not, why.
- A failed or partially-failed scenario run is valuable evidence — preserve logs, diagnose, document the fix, rerun. Never discard a failed attempt's evidence.

## Additional required tests (not full scenarios, but mandatory checks)

Backup failure + notification; invalid/unavailable backup destination; backup integrity failure (corrupt a piece, confirm detection); recovery using the secondary backup copy specifically (not just primary); scheduler execution verification (cron actually fires); security/privilege verification (unauthorized account cannot run backup/recovery operations).
