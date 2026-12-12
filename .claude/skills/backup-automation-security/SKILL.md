---
name: backup-automation-security
description: Build or review the Bash/Python/Cron automation engine around RMAN (preflight checks, locking, manifests, retries, notifications, logging) and the security boundaries of the FastAPI backend (least privilege, no SYSDBA to frontend, no generic SQL/RMAN execution via API). Use when working in scripts/, scheduler/, backend/, or config/.
---

# Backup Automation & Security Engineering

## Automation engine requirements (all mandatory per the brief)

Preflight: configuration validation, Oracle connectivity check, ARCHIVELOG verification, available storage check (critical given the ~20 GB disk budget — fail fast rather than letting RMAN run out of space mid-backup).

Execution safety: file-based job lock to prevent concurrent RMAN runs; clear exit-code handling distinguishing "RMAN succeeded", "RMAN failed", "preflight blocked the run"; structured (parseable) logging, not just free-text.

Integrity: SHA-256 manifest generated per backup set/piece; secondary-copy sync must verify checksums match after copy, not just that the copy command returned 0.

Reliability: configurable retry policy (bounded, not infinite) for transient failures (e.g. storage temporarily unavailable); error notification mechanism (even a simple local webhook/log-based "incident" entry counts, documented as a lab-scale implementation) with notification delivery time measured.

Observability: execution duration, backup size, and job history persisted (e.g. append-only JSON/SQLite job log) so the dashboard and the final report can show real history, not synthetic examples.

Retention: safe cleanup (obsolete-backup deletion, crosscheck) must respect recovery-window policy and confirm the secondary copy is verified before anything is purged from primary — never delete a backup that is the only remaining copy of something inside the recovery window.

## Security boundaries (enforced in backend/app/)

- Monitoring account: `SELECT`-only on required `V$` views (`V$DATABASE`, `V$INSTANCE`, `V$RMAN_BACKUP_JOB_DETAILS`, `V$BACKUP_SET`, `V$BACKUP_PIECE`, `V$ARCHIVED_LOG`, `V$RECOVERY_FILE_DEST`) — verify which are visible at CDB vs PDB level before assuming a query works from both contexts.
- Backup execution account: a restricted administrative mechanism (SYSBACKUP where the edition supports it) — never SYSDBA, and never exposed to any HTTP endpoint directly; the API only triggers predefined scripts under `scripts/`/`scheduler/`, passing no raw SQL/RMAN text from the client.
- No endpoint accepts arbitrary SQL, shell commands, file paths, or RMAN syntax from a request body — only an enum of predefined operation names with validated, typed parameters.
- All job-triggering endpoints require authentication; log who triggered what, when (audit trail).
- `.env`/`config/` hold all secrets; `.env.example` ships only placeholders; verify before every commit that no real credential, wallet, or backup file is staged (`git status`/`git diff` review, not just trusting `.gitignore`).

## Review checklist before considering this area "done"

- Can a concurrent second backup invocation actually be blocked by the lock (test it, don't just assume)?
- Does a simulated disk-full / unreachable-destination condition get caught by preflight rather than failing deep inside an RMAN run?
- Does the manifest's SHA-256 actually get verified on the secondary copy, and does a deliberately corrupted piece get caught?
- Does an unauthorized/under-privileged account genuinely get rejected when it tries a backup or recovery operation (test this, it's an explicit required test case)?
