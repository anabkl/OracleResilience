# 11 — Storage dashboard hardening (post-user-testing follow-ups)

Follow-up to the user's own hands-on testing of the merged dashboard
(real Level 0 trigger: SUCCESS, 69.2s, 2217.3 MB; primary 3.95 GB/23
pieces; secondary 10.28 GB/63 verified pieces). Addresses the 7 concrete
items raised before PR #1 can be merged.

## 1. Secondary-storage retention (dry-run, approval-gated)

`scripts/backup/retention_secondary.py` (+ `.sh` wrapper) identifies
secondary pieces safe to remove by comparing against RMAN's own catalog
(`V$BACKUP_PIECE WHERE status='A'`) — never inventing a new age/size
rule. Defaults to dry-run; only ever deletes with an explicit `--delete`
flag passed by the user, every time, never from Cron or the dashboard.

**Real, unplanned finding while building this:** the first version of
this script compared against primary's *physical directory listing*
(`docker exec ls`), which seemed equivalent to "what RMAN still
considers valid" but isn't. Investigating a discrepancy between that and
RMAN's catalog revealed that **without a dedicated RMAN recovery catalog
(deliberately avoided here for the lab-scale resource budget), the
controlfile's own circular backup-record bookkeeping can silently age a
piece's record out of `V$BACKUP_PIECE` under this project's write
pressure (15-minute archivelog cadence) well before `DELETE
OBSOLETE`/`EXPIRED` ever runs on it** — so the physical file on primary
becomes a permanent orphan RMAN no longer even tracks, let alone
attempts to delete. `CROSSCHECK BACKUP` only re-validates pieces already
in the catalog, so it never rediscovers these. Confirmed live: 40 such
orphaned files on primary right now, 6.48 GB, all superseded Level
0/Level 1/controlfile-autobackup generations from before this session's
own Level 0 run. Rewrote the script to compare secondary's manifest
against the catalog (the authoritative "still needed" signal) instead of
primary's directory, which correctly flags all 40 as safe candidates
regardless of whether their orphaned file still physically exists.

**Not fixed in this pass, flagged for later:** primary itself has the
same 6.48 GB of orphaned, un-tracked files accumulating on its own disk,
for the identical reason. This wasn't in the user's ask (which was
specifically about secondary retention) and isn't fixed here, but it's
the same root cause and worth a dedicated primary-side cleanup script in
a future pass — tracked as a known limitation below.

## 2 & 4. Storage page: coverage/integrity instead of a parity percentage, and historical vs. fresh verification

The old "secondary total as % of primary total" number was confusing by
construction — secondary legitimately retains more than primary's
current total simply by accumulating every piece ever synced, so the
percentage was frequently >100% and told the user nothing about whether
backups were actually safe.

`backend/app/routers/storage.py` adds `GET /api/storage/coverage`:
compares RMAN's current catalog piece names against the secondary
manifest and reports `covered_count`/`missing_from_secondary` (every
*currently valid* primary piece should have a verified secondary copy —
this is the actual safety claim that matters) plus `secondary_only_count`
(retention candidates, cross-referenced with item 1). Live right now:
23/23 primary pieces fully covered, 0 missing.

`GET /api/storage/secondary` now also returns `fresh_verification`: the
result of the last actual run of `scripts/backup/verify_secondary.py`
(itself updated to persist a timestamped report to
`backups/secondary/verify_report.json`), distinct from each manifest
entry's own `verified` flag (which only ever means "checksum matched
once, at sync time, possibly days ago"). The Storage page now shows both
explicitly rather than conflating "trusted once" with "just re-checked."

## 3. Live host disk space

`GET /api/storage/disk` — a real `shutil.disk_usage()` stat on the
secondary backup volume (no shell-out, no Docker socket), with `ok`/
`warn`/`critical` levels at 5 GB/2 GB free, against the ~20 GB budget
documented in `docs/architecture/environment.md`. Live right now: ~9.5
GB free, `ok`.

## 5. DR Lab: RMAN time vs. total recovery time vs. RPO

See `docs/runbooks/12-dr-lab-dashboard-update.md`.

## 6. Hydration warning — user-runnable confirmation

See `docs/runbooks/06-dashboard.md`'s updated section: a concrete,
2-minute test the user can run themselves (open the dashboard in an
Incognito/Guest window with extensions disabled) to confirm this
independently rather than taking the investigation's word for it.

## 7. Evidence preservation

The user's own manual Level 0 trigger (`level0_20261215T124427Z`,
69218ms, 2325059072 bytes — matches their reported 69.2s/2217.3 MB
exactly) was already captured automatically in
`evidence/metrics/job_history.jsonl` by the existing job-history
mechanism; committed as part of this change rather than left
uncommitted.

## Known limitations added by this pass

- Primary itself accumulates the same class of catalog-orphaned files
  secondary retention now cleans up — not addressed here, same root
  cause, same fix shape, future work.
- Retention candidates (primary and secondary) are currently discovered
  by RMAN's circular-controlfile-record aging "accidentally" doing the
  professor-mandated job of deciding what's obsolete, rather than solely
  by `DELETE OBSOLETE`/`EXPIRED` explicitly acting on them — functionally
  fine (the catalog is still the authoritative signal either way) but
  worth being honest that the *mechanism* by which records leave the
  catalog here is partly incidental rather than a deliberate action.
