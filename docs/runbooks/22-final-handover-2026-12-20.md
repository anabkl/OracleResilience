# Final technical handover — 2026-12-20

This covers the independent audit round requested on 2026-12-20, on top
of everything already landed on `fix/dashboard-auth-and-hardening`
(PR #1) in prior sessions. It does not repeat prior handover reports in
full — see `docs/runbooks/17-feature-verification-2026-12-20.md` and the
PR #1 comment thread for the full history before this round.

## 1. Executive summary

The core backup/recovery engineering (RMAN, retention, secondary sync,
DR Lab, dashboard) was already real and verified going into this round.
This round's job was an independent re-check plus the user's stated top
priority: get Cron's unattended execution to actually work, or prove
exactly why it can't yet. That investigation is now complete with real
evidence: **Cron's scheduling, deduplication, and tagging are fixed and
confirmed live; the one remaining blocker is a single macOS Full Disk
Access grant that only the user can make.** Everything else that could
be independently re-verified or safely fixed within this round's actual
constraints — a critically low-disk machine (dropped to 1.5 GB free
mid-session) — was done for real, not assumed.

## 2. Final architecture

Unchanged from prior sessions: Oracle (`oracle-free`, ARCHIVELOG+FRA) →
RMAN (Level 0/L1 diff/L1 cum/archivelog-only) → primary backups (in
`oracle-free`) → SHA-256-verified secondary copy → on-demand
`db-recovery` sandbox for DR drills → FastAPI/Next.js dashboard for
monitoring and predefined job triggers. New this round: Mode B
(`db-standalone`, isolated) was already proven in a prior session;
nothing in that architecture changed this round.

## 3. Problems discovered this round

1. The live system crontab was still the old, unmanaged, pre-marker
   installation — never actually reinstalled despite the installer
   having been improved in a prior session.
2. Information disclosure in `backend/app/main.py`: the Oracle-error
   503 handler echoed the raw exception string to the client.
3. `npm run lint` (apparently not previously run to completion) surfaces
   5 `react-hooks/set-state-in-effect` errors — a stricter lint rule
   flagging the standard fetch-on-mount pattern used across 5 files.
4. This machine's free disk dropped to 1.5 GB during the session —
   traced to ~50 GB of reclaimable Docker images/volumes/cache from
   *other, unrelated* projects on this machine, not from
   OracleResilience.

## 4. Problems fixed this round

1. Reinstalled the managed crontab for real (`install_crontab.sh`,
   no `--preview`): legacy duplicate lines removed, `OR_TRIGGERED_BY=cron`
   now genuinely live. Prior crontab backed up to
   `evidence/cron_backups/crontab_20261220T133544Z.bak` with a documented
   rollback command.
2. Fixed the information-disclosure finding: the raw Oracle exception
   string is now logged server-side only (`logger.warning`), never
   returned to the client. Confirmed the frontend never read that field
   before removing it. Verified by restarting the backend and re-checking
   `/api/health` and an authenticated 401 response.
3. Lint finding **not** refactored this round — assessed as low
   severity (the flagged pattern is tested-working, not a runtime bug)
   and refactoring 5 files under time/disk pressure was judged
   unnecessary churn; documented instead (`docs/runbooks/20-final-acceptance-matrix-2026-12-20.md`,
   row 13).
4. Disk-space cause documented, nothing pruned (out of scope/authority
   for this project to touch other projects' Docker resources) —
   `docs/operations/disk-space-urgent-finding-2026-12-20.md`.

## 5. Tests executed this round, with exact results

- `scripts/backup/retention_secondary.sh` (read-only): 25 pieces /
  2.17 GB correctly identified as outside the 7-day recovery window,
  nothing deleted. Candidate list: `evidence/retention/candidates_20261220T133752Z.json`.
- `scripts/backup/verify_secondary.sh`: 72/72 pieces re-hashed, 0
  mismatches, 0 missing, 0 untracked.
- `frontend`: `npm audit` → 0 vulnerabilities. `npx tsc --noEmit` → 0
  errors. `npm run lint` → 5 errors (documented, not fixed — see above).
- Backend: restarted after the `main.py` fix; `/api/health` → `{"status":"ok"}`;
  unauthenticated `/api/storage/coverage` → `401 {"detail":"Not authenticated"}`
  (gating still correct).
- Cron: watched live for a real scheduled firing after reinstalling the
  crontab. A new line landed in `evidence/logs/cron_archivelog.log` at
  `2026-12-20T13:45:05Z`: `Operation not permitted` — confirms cron fires
  unattended on schedule; confirms the FDA block is the only remaining
  issue, not a scheduling defect.
- `pip install pip-audit`: attempted, hung 8+ minutes (likely disk-pressure-related
  on this machine), stopped cleanly without completing — **not tested**,
  documented honestly in `docs/runbooks/21-dependency-scan-2026-12-20.md`.
- `scripts/data/measure_rpo.sh`: attempted, blocked by this session's own
  tool-permission policy before it could run — **not tested this round**.
  No old number is being presented as a new measurement.

## 6. RMAN verification evidence

Unchanged from before, re-confirmed this round: `verify_secondary.sh`
72/72 clean; `retention_secondary.sh` correctly fires on genuinely aged
pieces using `REPORT OBSOLETE` as sole authority, fail-closed, nothing
auto-deleted.

## 7. Cron unattended execution evidence

- Unified log (`/usr/bin/log show --predicate 'process == "cron"'`):
  real `cron[PID]` fork attempts at `15:45:00`, `16:08:47`, `16:17:27`,
  `16:30:00`, aligned with the `*/15 * * * *` schedule.
- Direct log evidence: `evidence/logs/cron_archivelog.log`,
  `cron_level1_differential.log`, `cron_level1_cumulative.log` all
  contain `Operation not permitted`, timestamped at the exact scheduled
  minutes.
- Confirmed exact blocking executable: `/usr/sbin/cron` (via `ps aux` +
  `/System/Library/LaunchDaemons/com.vix.cron.plist`).
- Exact remediation documented: `docs/runbooks/19-cron-fda-root-cause-2026-12-20.md`
  (System Settings → Privacy & Security → Full Disk Access → add
  `/usr/sbin/cron`).
- **Not** marked VERIFIED: no successful unattended run has actually
  happened yet. This is BLOCKED, not FIXED, pending your own action.

## 8. Measured RPO/RTO

- RTO: 46s/6s/37s core RMAN time for Scenarios A/B/C — measured in a
  prior session, re-cited here, not re-measured this round (no new DR
  Lab run was executed).
- RPO: methodology real and documented
  (`docs/runbooks/14-rpo-measurement-methodology.md`); a fresh
  remeasurement attempt this round was blocked before it ran (see §5).
  The live-Cron worst-case RPO figure remains BLOCKED on item 7 above,
  same as every prior session — no reused number is presented as new.

## 9. Security audit findings

- One real finding this round, fixed: information disclosure of raw
  Oracle error text in 503 responses (§4.2).
- Everything previously verified (auth gating, least-privilege accounts,
  no SQL/shell/RMAN injection surface, CORS scope, no secrets in tracked
  files) re-spot-checked, unchanged.
- Dependency vulnerability scan: frontend clean (0), Python side not
  tested this round (environment-blocked, see §5).

## 10. Fresh-clone reproducibility results

**Not re-executed this round.** A prior session already cloned
`fix/dashboard-auth-and-hardening` explicitly into a scratch directory,
confirmed a 1.6 MB clone, intact executable bits, and a clean
`make doctor` run. A second fresh-clone attempt this round was skipped
on purpose: free disk was at 1.5 GB, and duplicating even the smaller
dependency set risked destabilizing the machine for no safety-relevant
new information. This is marked PARTIAL, not VERIFIED, in the
acceptance matrix, with the exact reason stated.

## 11. Mode A / Mode B results

**Not re-executed this round** (same disk-risk reasoning as §10).
Mode A (`oracle-free` reuse) and Mode B (`db-standalone`) were both
already proven end-to-end in a prior session, including a full
stop-Mode-A/run-Mode-B/teardown-Mode-B/restart-Mode-A cycle that
confirmed `oracle-free`'s own coursework schemas and row counts were
unchanged afterward. Nothing from that evidence is being re-presented
as newly measured; it's cited as still-standing prior evidence.

## 12. Current disk usage

`df -h /`: **1.5 GB free**, down from ~6 GB at session start — a real,
urgent finding, not an OracleResilience-caused problem. Root cause and
exact (user-driven) remediation: `docs/operations/disk-space-urgent-finding-2026-12-20.md`.

## 13. Data preservation requirements

Unchanged from the prior session's `docs/operations/local-state-inventory.md`:
~21 GB of irreplaceable RMAN backup data (primary in `oracle-free`,
secondary on disk), no genuinely separate external destination found on
this machine (both the external volume and iCloud Drive resolve to the
same physical boot disk). Still **BLOCKED** pending you supplying a real
external destination — unchanged, not re-litigated this round.

## 14. Safe cleanup plan

No change to the previously-proposed plan; `make clean-help` still gives
the exact read-only breakdown. New information this round: the single
highest-leverage disk fix available on this machine is **not**
OracleResilience-related at all — it's the ~50 GB of reclaimable Docker
resources from other projects (§3.4, §12) — which this project correctly
has no authority to touch.

## 15. Remaining manual actions, with exact commands

1. **Grant Full Disk Access to `/usr/sbin/cron`** — System Settings →
   Privacy & Security → Full Disk Access → + → `Cmd+Shift+G` →
   `/usr/sbin/cron` → enable. Verify:
   ```bash
   tail -5 ~/Desktop/Oracle_Projet/OracleResilience/evidence/logs/cron_archivelog.log
   ```
   after the next `:00/:15/:30/:45` boundary.
2. **Reclaim disk space** (your call, not run automatically):
   ```bash
   docker image prune -a
   docker builder prune
   ```
   only while `oracle-free` is running (see
   `docs/operations/disk-space-urgent-finding-2026-12-20.md` for why).
3. **Decide on the ~21 GB backup export** — supply a genuinely separate
   external destination, or accept the data stays local for now.
4. **Decide on SYS credential rotation / Git-history rewrite** for the
   one historical exposure (`f4fc27f`/`afa8749`) — proposed procedure in
   `docs/runbooks/13-sys-credential-rotation.md`, not executed.
5. **Re-run `pip install pip-audit && pip-audit`** once disk headroom
   allows, to close the one untested dependency-scan gap.
6. **Decide whether to refactor the 5 lint findings** in frontend fetch-on-mount
   effects, or accept them as documented, non-blocking, pre-existing.

## 16. Updated PR #1

`https://github.com/anabkl/OracleResilience/pull/1` — still open, still
targeting `main`, not merged. This round's 2 commits (`801407a`,
`9a4826d`) pushed to `fix/dashboard-auth-and-hardening`; a PR comment
with this round's summary follows separately.

## 17. Release readiness recommendation

See §18 for the explicit decision.

## 18. Verified facts / remaining blockers / recommendations

**VERIFIED FACTS:**
- Cron fires unattended on schedule (confirmed via OS unified log + a
  live-watched firing); the failure mode is identical and reproducible
  every time (`Operation not permitted`).
- The exact blocking executable is `/usr/sbin/cron`.
- Secondary backup integrity: 72/72 verified, 0 mismatches.
- Retention logic correctly and safely identifies 25 obsolete pieces
  without deleting anything.
- Frontend has 0 dependency vulnerabilities and a clean TypeScript
  build.
- A real information-disclosure bug was found and fixed in the backend.
- This machine's disk crisis is dominated by unrelated Docker bloat, not
  this project.

**REMAINING BLOCKERS (not fixable without your action):**
- Full Disk Access grant for `/usr/sbin/cron` (Cron unattended success).
- A genuinely separate external destination for the ~21 GB backup
  export.
- SYS credential rotation / Git-history decision.
- Critically low disk (1.5 GB) limits what further testing (fresh-clone
  retest, Mode A/B re-execution, Python dependency scan) can safely run
  in this environment right now.

**RECOMMENDATIONS:**
- Grant the FDA permission, then re-check the Cron logs — this is a
  5-minute action that would very likely close the single largest
  remaining gap in the whole project.
- Free real disk headroom (via the Docker image/build-cache prune
  commands above) before attempting another fresh-clone or Mode B test.
- Treat the 5 lint findings and the untested Python dependency scan as
  low-priority, documented, non-blocking follow-ups.
