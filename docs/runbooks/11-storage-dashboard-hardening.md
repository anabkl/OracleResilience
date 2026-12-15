# 11 — Storage dashboard hardening (post-user-testing follow-ups)

Follow-up to the user's own hands-on testing of the merged dashboard
(real Level 0 trigger: SUCCESS, 69.2s, 2217.3 MB; primary 3.95 GB/23
pieces; secondary 10.28 GB/63 verified pieces). Addresses the 7 concrete
items raised before PR #1 can be merged.

## 1. Secondary-storage retention (dry-run, approval-gated)

**Superseded by a second pass — see
`docs/runbooks/12-uncataloged-pieces-investigation.md` for the full,
corrected story.** The version first shipped here compared secondary's
manifest against `V$BACKUP_PIECE WHERE status='A'` queried from
`FREEPDB1`, and reported 40 "orphaned" pieces as retention candidates,
theorizing controlfile circular-record aging as the cause. An
independent review correctly rejected the entire premise: catalog-row
absence is not proof of obsolescence. Re-investigating properly found
the controlfile-aging theory **does not hold** (the `BACKUP PIECE`
record section was at 64/1006 — nowhere near full — and
`CONTROL_FILE_RECORD_KEEP_TIME` hadn't even elapsed), that 31 of the 40
were a CONTAINER-visibility bug in the diagnostic query itself (fully
cataloged, just invisible to a PDB-scoped query), and that the remaining
9 are real, intact, still-needed backups — confirmed by an actual
isolated restore in `db-recovery` that used one of them and produced a
correct database state. `scripts/backup/retention_secondary.py` was
rewritten to use RMAN's own `REPORT OBSOLETE` as the sole source of
truth (currently reports zero obsolete pieces, which is the correct,
real answer right now), with a mandatory fresh-recheck-before-delete
step. See runbook 12 for the complete investigation and final design.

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
