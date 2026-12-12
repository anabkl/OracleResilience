# Proposed RPO/RTO Targets and Justification

These are **engineering targets we propose and must justify**, not numbers imposed by the professor's documents (neither PDF specifies numeric RPO/RTO — they require that targets be *defined before testing* and *measured results compared against them*, per Acceptance Criterion AC-4 and General Guidelines §4.5). Defined here **before** any recovery experiment is executed, per Guidelines §4.5 ("Before conducting your tests, you must define measurable indicators").

## Business context driving the targets

The fictional client is an insurance company processing policies, claims, and payments — financially significant, individually small transactions, moderate write volume, no hard real-time requirement (unlike e.g. a trading system). A loss of the last few minutes of claims/payments is costly but not catastrophic; a multi-hour outage of the claims system is a real business problem (regulatory and customer-facing) but not an immediate safety issue.

## Proposed targets

| Objective | Target | Justification |
|---|---|---|
| **RPO** | ≤ 15 minutes | Archived redo logs will be backed up frequently (see below) so that no more than ~15 minutes of committed transactions are exposed to loss between an incident and the last recoverable point. Achievable on lab hardware without excessive archive-log churn. |
| **RTO** | ≤ 60 minutes | On a single Oracle Free instance with a lab-scale dataset (thousands, not millions, of rows), restore + recover + open + verify is expected to complete well under an hour; this gives headroom for diagnosis time, which a real incident would also require. |
| **Recovery window** | 7 days | Matches a realistic short-cycle retention policy for a lab-scale system: long enough to cover a missed weekend backup cycle, short enough to fit the ~20 GB disk budget documented in `environment.md`. |

## What must be true for RPO ≤ 15 min to hold

- Archived redo log backups must run at least every 15 minutes (or on a log-switch trigger), independent of the full/incremental backup schedule.
- The secondary-copy sync delay must be added to the RPO budget if the secondary copy is the one used for recovery (documented explicitly — see `architecture.md` §3 on secondary-copy simulation limits).
- This target will be validated empirically in Scenario B (datafile recovery) and Scenario C (PITR), where the observed data loss (lost committed transactions) is counted directly, not estimated.

## What must be true for RTO ≤ 60 min to hold

- RTO clock starts at "incident declared / recovery decision made" and stops when the database is open, accessible, and business-data-verified (not merely "RMAN reports SUCCESS") — this distinction is enforced throughout (`RESTORE VALIDATE` is never conflated with an actual restore+recover, per the brief).
- Will be measured for all three mandatory scenarios (A: full DB, B: datafile, C: PITR) independently, since restore scope differs.

## Methodology commitment

- All of RPO, RTO, backup duration/size, success rate, storage usage, and lost/recovered transaction counts are collected by the Python measurement framework (`scripts/lib/measurement.py`, to be built) using timestamped, uniquely-identifiable transaction markers inserted by the synthetic data generator, plus Oracle SCN/timestamp correlation.
- Results are exported to JSON and CSV under `evidence/metrics/` and are never fabricated — a failed or partially-failed experiment is preserved and reported honestly, per the brief's explicit instruction.
