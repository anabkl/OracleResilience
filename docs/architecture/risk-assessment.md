# Data-loss risk assessment (Implementation step 1)

Client: an insurance company whose policies, claims and payments live in
Oracle. Before this project: NOARCHIVELOG mode, no automated backup, no tested
restore. Likelihood (L) and impact (I) on a 1-5 scale; score = L × I.

| # | Threat | Example | L | I | Score before | Control implemented | Validated by | Residual |
|---|---|---|---|---|---|---|---|---|
| R1 | Media failure | disk sector or datafile lost | 3 | 5 | 15 | ARCHIVELOG + datafile-level RESTORE/RECOVER online | DR scenario B (RPO 0) | Low |
| R2 | Human error | mass DELETE committed by mistake | 4 | 4 | 16 | PDB point-in-time recovery to SCN, audit trail | DR scenario C | Low (work after the SCN must be re-entered) |
| R3 | Site disaster | server, VM or room lost | 2 | 5 | 10 | separate SHA-256 verified copy, rebuild on recovery server | DR scenario A | Medium: copy is on the same physical host in the lab |
| R4 | Backup silently unusable | corrupt or missing piece | 3 | 5 | 15 | RESTORE VALIDATE CHECK LOGICAL, daily SHA-256 audit of the copy | tests T05, T08 | Low |
| R5 | Backup job fails unnoticed | DB down, disk full, bad path | 3 | 4 | 12 | preflight, retry, job history, webhook alerts | tests T06, T07 | Low |
| R6 | Storage exhaustion | FRA or disk full stops archiving | 3 | 4 | 12 | FRA threshold in preflight, retention = 7-day window, DELETE OBSOLETE | test T03, preflight | Low |
| R7 | Credential leak / abuse | password in Git, over-privileged account | 2 | 5 | 10 | `.env` 0600 untracked, SYSBACKUP-only operator, read-only monitor, creds on stdin | tests T10–T14 | Low |
| R8 | Ransomware on backups | attacker deletes/encrypts copies | 2 | 5 | 10 | copy read-only (0444), checksums detect tampering | test T08, T15 | **High**: no immutable off-site storage (see future work) |
| R9 | Loss of online redo with the site | last minutes not archived | 3 | 3 | 9 | archivelog every 15 min (prod schedule) | scenario A ledger | Medium: RPO ≤ 15 min by design |

## Targets derived from this assessment

- **RPO ≤ 15 min** for site loss (R3/R9), **0** for media failure (R1).
- **RTO ≤ 60 min** for every scenario, measured end to end.
- **Recovery window 7 days** (R2: errors are usually found within a week).

See `rpo-rto-targets.md` for the justification and `evidence/metrics/KPI_REPORT.md`
for the measured values.
