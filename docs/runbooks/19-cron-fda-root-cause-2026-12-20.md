# Cron root cause, confirmed live — 2026-12-20

## What was found

The crontab was not actually broken at the scheduling level — `cron`
genuinely wakes up and attempts the jobs on schedule. Confirmed directly
from this machine's unified log (`/usr/bin/log show --predicate
'process == "cron"'`): cron forked to execute a job at `16:30:00`,
`16:17:27`, `16:08:47`, `15:45:00` (local time) on 2026-12-20, matching
the archivelog job's `*/15 * * * *` schedule.

Every one of those attempts failed identically, captured directly in
the real log files it was writing to as it ran:

```
evidence/logs/cron_archivelog.log:
/bin/bash: scripts/backup/run_backup_job.sh: Operation not permitted

evidence/logs/cron_level1_differential.log:
/bin/bash: scripts/backup/run_backup_job.sh: Operation not permitted

evidence/logs/cron_level1_cumulative.log:
/bin/bash: scripts/backup/run_backup_job.sh: Operation not permitted
```

`Operation not permitted` when a shell tries to exec a script — not
`No such file or directory`, not a permissions-bits (`chmod`) issue, and
not a PATH issue — is the exact signature of macOS's privacy protection
(TCC) blocking a process from a protected special folder. This project
lives under `~/Desktop/...`, and **Desktop** is one of the folders macOS
restricts by default, separately from ordinary Unix file permissions.

## Exact executable that needs the permission

```
/usr/sbin/cron
```

Confirmed via `ps aux` (running as `root`, managed by launchd:
`/System/Library/LaunchDaemons/com.vix.cron.plist`). This is the
responsible process TCC attributes the access attempt to — not `bash`,
not `run_backup_job.sh` itself.

## Exact fix (requires your own interaction — I cannot grant this programmatically)

TCC grants can only be made through the macOS GUI (or an MDM profile);
there's no command-line way to add a Full Disk Access entry.

1. Open **System Settings** → **Privacy & Security** → **Full Disk Access**.
2. Click the **+** button.
3. Press **Cmd+Shift+G** in the file picker, type `/usr/sbin/cron`, and
   add it. (`cron` won't appear in the normal Applications list — you
   have to navigate to the raw path.)
4. Make sure the toggle next to it is **on**.
5. You do **not** need to restart anything — `cron` itself doesn't need
   to relaunch for this to take effect on its next job attempt, but if a
   firing shortly after granting it still fails, restart cron once:
   `sudo launchctl kickstart -k system/com.vix.cron`.

## Exact verification command (run this yourself, or ask a future Claude Code session to run it after you've granted the permission)

```bash
# Wait for the next 15-minute boundary (:00/:15/:30/:45), then:
tail -5 ~/Desktop/Oracle_Projet/OracleResilience/evidence/logs/cron_archivelog.log
```

- Still shows `Operation not permitted` → the permission wasn't granted
  to the right binary, or hasn't taken effect yet — try the
  `launchctl kickstart` step above.
- Shows real `run_backup_job.sh` output (preflight checks, an RMAN log
  reference, "Job succeeded"/"Job failed" from `record_job_history.py`)
  → it's working. Cross-check with:
  ```bash
  tail -5 ~/Desktop/Oracle_Projet/OracleResilience/evidence/metrics/job_history.jsonl
  ```
  looking for a fresh entry with `"triggered_by": "cron"`.

## What was fixed this session, independent of the FDA grant above

- **Duplicate/legacy crontab entries removed.** The live crontab held 4
  unmarked legacy OracleResilience lines installed before this
  project's marker-based installer existed. `install_crontab.sh` was
  re-run for real this session: backed up the prior crontab to
  `evidence/cron_backups/crontab_20261220T133544Z.bak` (rollback:
  `crontab evidence/cron_backups/crontab_20261220T133544Z.bak`), removed
  the legacy lines, installed the current managed block. Verified via
  `crontab -l` afterward: exactly one archivelog/level1_differential/
  level1_cumulative/level0 line each, no duplicates.
- **`OR_TRIGGERED_BY=cron` is now actually live** in the installed
  crontab — the legacy lines being replaced **never set this**, so even
  if they had fired successfully, nothing would have ever been
  recorded as `triggered_by: "cron"`. This was a second, independent
  reason the project could never have produced the evidence this
  section asks for, on top of the FDA block.
- **A real PATH gap was already addressed in `scheduler/crontab.oracleresilience`**
  before this session (explicit `PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin`,
  since vixie-cron's documented default `PATH=/usr/bin:/bin` excludes
  where Homebrew puts `docker`/`python3` on Apple Silicon) — confirmed
  still present and correctly installed.
- **A lock-contention gap was already addressed**: archivelog and
  level1_differential used to both land on `:00` of their respective
  periods, and the shared pipeline lock fails fast rather than queuing
  — so the loser would silently never run. `level1_differential` is now
  offset to `:05`.

## Confirmed again after reinstalling the managed crontab

After `install_crontab.sh` was run for real (see above — legacy lines
removed, `OR_TRIGGERED_BY=cron` now live), the very next scheduled firing
was watched live: `evidence/logs/cron_archivelog.log` received a new line
at `2026-12-20T13:45:05Z` — `/bin/bash: scripts/backup/run_backup_job.sh:
Operation not permitted`, the same error as before. This is the expected
result: reinstalling the crontab fixes scheduling/deduplication/tagging,
none of which were ever the actual blocker. It does not and cannot fix a
macOS TCC permission — that is confirmed to still be the one remaining gap.

## Status

**BLOCKED on your own macOS Settings action**, not on anything fixable
from a script. Everything else about the Cron setup (scheduling itself,
deduplication, PATH, lock contention, `triggered_by` tagging) is fixed
and verified. The moment Full Disk Access is granted to `/usr/sbin/cron`,
the very next 15-minute boundary should produce a real, evidenced
unattended run — no further code change should be needed.
