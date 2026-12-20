# Troubleshooting

Real failure modes this project has actually hit during development,
how each was diagnosed, and the actual fix — not a generic troubleshooting
checklist.

## `make doctor` reports low disk space

This project was built on a Mac with as little as ~6 GB free. `make doctor`
only fails below 3 GB (too little margin for anything to run safely) and
warns below 20 GB (the documented comfortable budget — see
`docs/architecture/environment.md`). A warning does not block Mode A
setup against an already-configured `oracle-free`; it does mean there's
little margin for a fresh Oracle image pull or sustained backup growth.
Run `make clean-help` for a real, measured breakdown of what's reclaimable.

## `make doctor` / `make start` flags a port as "already in use"

Three real causes have actually occurred here:

1. **It's `oracle-free`'s own listener.** `doctor.sh` checks whether
   `oracle-free` is running and, if so, treats port 1521 being owned by
   Docker's own port-forward as expected — not a conflict.
2. **It's this project's own backend/frontend, started by a previous
   `make start`.** `doctor.sh` checks `.run/*.pid` and reports this as
   expected too.
3. **It's a genuinely unrelated leftover process** — e.g. a `next dev`
   server from an earlier, unrelated session that was never stopped. This
   has actually happened during development (a stray `next-server`
   process held port 3000 for days). Find and stop it yourself:
   `lsof -nP -iTCP:3000 -sTCP:LISTEN` to identify the PID, then decide
   whether it's safe to stop (this project's tooling deliberately never
   kills a process it didn't start itself without asking first).

A related, earlier incident: a stale Docker port-forward from a
*different* stopped project silently intercepted `localhost:8000`
during dashboard debugging — the symptom looked like the backend was
broken when it was actually never being reached. See
`docs/runbooks/06-dashboard.md` for the full diagnosis.

## `docker exec` commands that pipe SQL via a heredoc silently do nothing

If a script runs `docker exec <container> sqlplus ... <<'SQL' ... SQL`
**without `-i`**, Docker does not attach the container's stdin to the
heredoc at all — `sqlplus` gets immediate EOF, runs nothing, and still
exits 0. This produces a false "success" with no actual query having
run. Always use `docker exec -i`. This was a real bug caught in this
project's own `scripts/setup/health_check.sh` and `setup.sh` (fixed by
adding `-i`); every pre-existing script under `scripts/backup/` and
`scripts/db/` already used `-i` correctly.

## Docker Desktop itself isn't running

`docker ps` fails with `failed to connect to the docker API at
unix:///...docker.sock`. This happens whenever the Mac restarts or
Docker Desktop is quit — `oracle-free` then shows `Exited (137)` (a
SIGKILL from the daemon going down, not something this project did).
Start Docker Desktop, wait for `docker info` to succeed, then
`docker start oracle-free` (non-destructive — the container's data
volume is untouched by a stop/start cycle) or just run `make setup`,
which does this for you.

## Dashboard shows a hydration warning in the browser console

Confirmed (by reproducing it live, then checking the actual warning
text) to be browser-extension DOM injection racing React's hydration,
not an application bug — see `docs/runbooks/06-dashboard.md`. Verify in
a private/incognito window with extensions disabled before assuming
this project's code is at fault.

## Cron jobs aren't firing on schedule

Two macOS-specific blockers were found on the original development
machine, neither an application bug:

- **Full Disk Access**: macOS's TCC privacy layer can deny `cron`'s own
  `exec` access to scripts under `~/Desktop`, failing silently (no error
  in the crontab's own log — the job just never appears to have run).
  Grant Full Disk Access to `/usr/sbin/cron` (or to your terminal
  app if it's the one invoking crontab) in System Settings → Privacy &
  Security.
- **A hanging `crontab -l`/`crontab -e` write**: some machines have had
  `crontab` itself hang indefinitely rather than erroring. The installer
  (`scripts/scheduler/install_crontab.sh`) supports a `--preview` mode
  that computes the exact resulting crontab without ever calling
  `crontab -w`, specifically so you can verify correctness before
  attempting the (potentially-hanging) real write.

See `docs/runbooks/07-cron-validation.md` for the full writeup and the
`triggered_by: cron` vs `manual` field in `evidence/metrics/job_history.jsonl`
that's the only reliable way to confirm a run was actually unattended.

## `make test`'s secondary-copy integrity check reports mismatches

This means a file in `backups/secondary/` has a different SHA-256 than
the one recorded when it was synced — treat this as a real data
integrity problem, not a flaky test. Check `evidence/retention/` and the
sync logs for when that piece was last copied, and whether the primary
copy inside `oracle-free` is still intact before deciding how to recover.

## `npm install` prints `ERESOLVE` peer-dependency warnings

`eslint-config-next@16.5.1`'s own `eslint-plugin-import`/`-jsx-a11y`/
`-react` sub-dependencies declare a peer range that doesn't yet include
`eslint@10` (this project's root `eslint` version). npm resolves this
automatically (it only *warns*, doesn't fail) and installs cleanly with
0 vulnerabilities — this is a known, cosmetic lag in the Next.js
ecosystem's own peer-dependency ranges, not a bug in this project.
