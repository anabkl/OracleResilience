# 07 — Cron and backup automation validation

Validates the requirements in the project brief's "Cron and backup
automation validation" section against `scripts/backup/run_backup_job.sh`
and the schedule in `scheduler/crontab.oracleresilience`. Each item below
is marked with what was actually run and what it actually showed — not
what should happen in theory.

## Two blockers that are genuinely outside this project's control

These are **not** app bugs and cannot be fixed by editing scripts. Both
require one-time manual action in macOS's GUI, by the machine's owner.
Until both are cleared, "the first unattended Cron execution actually
runs successfully" (the brief's own wording) **cannot be verified**, only
simulated by invoking the job script directly (see below, which exercises
the identical code path cron would use, just triggered by hand instead
of by cron).

**1. Full Disk Access denies cron exec access under `~/Desktop`.**
`evidence/logs/cron_archivelog.log` shows repeated
`/bin/bash: scripts/backup/run_backup_job.sh: Operation not permitted`
for every `*/15` firing since the schedule was first installed — this is
macOS's TCC (Transparency, Consent and Control) subsystem refusing the
system `cron` daemon exec access to a script under the user's protected
`~/Desktop` folder. Not a chmod/ownership issue — `ls -la` and manual
execution both work fine as the logged-in user. Fix (one-time, GUI,
cannot be scripted): System Settings → Privacy & Security → Full Disk
Access → enable it for `/usr/sbin/cron`.

**2. Writing the crontab itself hangs indefinitely.** Separately from
(1), every attempt this session to *install or update* the crontab —
`crontab <file>` or `( ... ) | crontab -`, including through the new
idempotent installer below — hung past any reasonable timeout. Three
separate attempts left `crontab` child processes stuck in the process
table (confirmed via `ps aux`, state `S`, never progressing); killing
them did not change the outcome of a subsequent clean attempt, and no
stale lock file was found at the (permission-denied, as expected)
`/usr/lib/cron/tabs/` path. `crontab -l` (read) works instantly and
correctly every time — only the write path hangs. This is consistent
with a macOS authorization prompt for crontab modification that nothing
is present to click, but it was not possible to confirm from the command
line. **Practical effect: the corrected schedule (PATH fix + timing fix,
below) exists in `scheduler/crontab.oracleresilience` but could not be
installed into the live crontab this session.** The user will need to
run `scripts/scheduler/install_crontab.sh` themselves from an interactive
terminal (where any such prompt would be visible) after confirming (1)
is resolved.

## What was fixed in the schedule itself (not yet live — see blocker 2)

- **PATH.** cron's environment does not include `/opt/homebrew/bin` or
  `/usr/local/bin`, where this machine's Homebrew-installed `python3` and
  `docker` actually live (`which python3` → `/opt/homebrew/bin/python3`,
  `which docker` → `/usr/local/bin/docker`). Added an explicit `PATH=`
  line to `scheduler/crontab.oracleresilience` covering both. This was
  never actually exercised under a real unattended cron run before now
  (blocker 1 fired first every time), so the previous file's claim that
  "nothing here depends on an interactive shell's PATH" was an untested
  assumption, now corrected.
- **Scheduling overlap.** `archivelog` (`*/15`) and `level1_differential`
  (`0 * * * *`) both landed on the hour at `:00`. The overlap lock
  (`scripts/lib/common.sh:acquire_lock`) fails fast rather than queuing
  (verified below), so the loser of that collision would have been
  silently skipped every single hour, not delayed — a real, if subtle,
  scheduling bug. Moved `level1_differential` to `:05`.
- **Idempotent install.** `scripts/scheduler/install_crontab.sh` replaces
  only a clearly-marked block (`# >>> OracleResilience managed block...`)
  in the user's crontab, leaving every other entry untouched, and is safe
  to re-run (`--remove` to uninstall). Previously the documented install
  method was a manual `crontab -l | cat >> ... | crontab -` one-liner
  with no duplicate protection.

## Verified by direct invocation (bypassing cron, since cron itself is
## blocked by item 1 above — same script, same code path, run by hand)

All of the following used the real `oracle-free` container and the real
automation scripts, nothing mocked:

- **Preserve unrelated Cron jobs / no duplicates.** `crontab -l` before
  any change in this session showed only the 4 original OracleResilience
  lines (no other jobs present on this machine to preserve); confirmed
  no duplication occurred from the (failed) install attempts since none
  of them actually modified the live crontab (writes never completed).
- **Overlap prevention.** Launched two `archivelog` runs back to back
  (one backgrounded, one immediate). The second was refused instantly:
  `[ERROR] Job 'backup_job' is already running (pid ..., lock:
  evidence/.locks/backup_job.lockdir). Refusing to start a concurrent
  run.` (exit 1). The first completed normally (exit 0). Confirms
  `acquire_lock` works as designed — see "scheduling overlap" above for
  why this made the `:00`/`:00` collision worth fixing rather than
  relying on this as a safety net.
- **oracle-free unavailable.** Stopped the container (`docker stop
  oracle-free` — non-destructive, restarted immediately after per
  CLAUDE.md rule 2), ran `run_backup_job.sh archivelog`: preflight
  caught it cleanly — `[ERROR] Container 'oracle-free' is not running.`
  — aborted before touching RMAN, recorded `FAILED` in job history, exit
  1, and released its lock correctly (confirmed empty
  `evidence/.locks/` afterward, so a later run isn't blocked by a stale
  lock from a failed one). Business data (`FREEPDB1`, `READ WRITE`,
  `ARCHIVELOG`) confirmed unaffected after restart via the dashboard's
  own `/api/overview/database` endpoint.
- **Controlled backup failure + notification.** Repeated the same
  oracle-free-stopped test with `NOTIFY_WEBHOOK_URL` pointed at a local
  test HTTP receiver (a throwaway Python `BaseHTTPRequestHandler` bound
  to `127.0.0.1:8999`, used only for this test and torn down after —
  never a real external destination). Received, verbatim:
  `{"project": "OracleResilience", "status": "FAILED", "job_type":
  "archivelog", "message": "Job archivelog_20261215T043735Z: preflight
  checks failed, backup not attempted."}`
- **Real notification delivery (success path).** Same receiver, oracle-free
  running normally: triggered a real `archivelog` job, received:
  `{"project": "OracleResilience", "status": "SUCCESS", "job_type":
  "archivelog", "message": "Job archivelog_20261215T043712Z: backup=SUCCESS
  sync=SUCCESS duration=11912ms attempts=1 bytes_added=31036928"}`
  `.env`'s `NOTIFY_WEBHOOK_URL` was restored to empty immediately
  afterward (left unset is the documented, valid lab-scale default — see
  `scripts/backup/notify.sh`).
- **Secondary backup checksums.** `sync_secondary.py` only hashes a
  piece once, at copy time, then trusts its manifest forever — reasonable
  for job-run performance, but it meant nothing re-checked an
  already-synced file against bit rot or local corruption after the
  fact. Added `scripts/backup/verify_secondary.py` (+ its `.sh`
  wrapper) as an independent, standalone re-verification: re-hashes
  every file physically present in the secondary copy and compares
  against the stored manifest `sha256`, reporting mismatches, missing
  files, and untracked files. Run for real against the actual secondary
  copy: `[verify] 38 verified, 0 mismatch(es), 0 missing, 0 untracked.`
  Deliberately **not** wired into every `run_backup_job.sh` run — that
  would mean re-reading the entire, ever-growing secondary copy on every
  15-minute archivelog job, wasted CPU/IO on a resource-limited lab
  machine. Intended to be run periodically (e.g., weekly, by hand or via
  a separate low-frequency cron line) instead.
- **Retention / storage consumption.** `SHOW RETENTION POLICY` against
  the live instance confirms `CONFIGURE RETENTION POLICY TO RECOVERY
  WINDOW OF 7 DAYS;` is actually in effect, and
  `rman/validation/crosscheck_and_cleanup.rman` (run after every job)
  issues `DELETE NOPROMPT OBSOLETE`/`EXPIRED` to enforce it. This project
  is only ~3 days old, so nothing has yet aged past the 7-day window —
  **the actual pruning behavior has not yet been exercised by real
  obsolescence**, only the configuration and the command that will
  enforce it once something is old enough. Documented honestly as
  "configured and will fire, not yet observed firing" rather than
  claimed as fully proven.

## Not yet re-verified after this session's fixes

Because of blocker 2, the corrected `scheduler/crontab.oracleresilience`
(PATH fix, `:05` offset fix) has not yet been installed into a live
crontab and therefore not yet observed actually firing unattended. This
remains open until the user runs `scripts/scheduler/install_crontab.sh`
themselves (after resolving blocker 1) and the next `*/15` cycle produces
a clean `evidence/logs/cron_archivelog.log` entry instead of the current
"Operation not permitted" lines.
