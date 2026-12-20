# Quickstart

This walks through getting OracleResilience running from a fresh
`git clone`, in Mode A — reusing an existing `oracle-free` Oracle
container (see `docs/decisions/0003-reuse-existing-oracle-free-instance.md`
for why). If you don't have `oracle-free` running yet, see
"If you don't have `oracle-free` yet" below.

## 1. Clone and check your environment

```bash
git clone https://github.com/anabkl/OracleResilience.git
cd OracleResilience
make doctor
```

`make doctor` checks Docker, Python 3.10+, Node 20+, free disk space,
Docker's memory ceiling, and whether ports 1521/1523/8001/3000 are free.
It never changes anything — read its output before continuing. A
`[fail]` line blocks `make setup`; a `[warn]` line is informational.

## 2. Run setup

```bash
make setup
```

This is a single, idempotent command — safe to re-run any time, including
on a machine that already has everything configured. It:

1. Runs `make doctor` again and stops if it fails.
2. Generates `.env` from `.env.example` with independently-random local
   credentials (never overwrites an existing `.env` unless you pass
   `--force` to `scripts/setup/init_env.sh` directly).
3. Starts `oracle-free` if it's stopped (never recreates or removes it).
4. Creates the two least-privilege database accounts this project needs.
5. Enables ARCHIVELOG mode + the Fast Recovery Area.
6. Applies the insurance schema, RMAN persistent configuration, and
   seeds the synthetic dataset.
7. Creates both Python virtual environments and installs pinned
   dependencies.
8. Installs frontend dependencies.

If you don't have `oracle-free` at all, `make setup` tells you so and
stops — it will not create a database for you (Mode B, a standalone,
from-scratch setup, is tracked separately — see
`docs/architecture/mode-b-standalone.md` if present, or the project's
README for current status).

## 3. Start the dashboard

```bash
make start
```

Starts the backend (`http://127.0.0.1:8001`) and frontend
(`http://127.0.0.1:3000`) as background dev processes. This never starts,
stops, or touches `oracle-free`/`db-recovery` — only these two app
processes.

Open `http://127.0.0.1:3000` and log in with the credentials from
`.env` (`API_AUTH_USERNAME` / `API_AUTH_PASSWORD`) — run
`make credentials` to confirm they're set without ever printing the
actual values.

## 4. Verify it actually works

```bash
make test
```

Runs real checks: database connectivity, backend `/api/health`, frontend
reachability, a real SQL query through the read-only monitoring account,
a full secondary-copy integrity re-hash, and a frontend TypeScript
typecheck. This is not a mocked test suite — every check talks to the
real, running stack.

## Everyday commands

| Command | What it does |
|---|---|
| `make status` | What's currently running |
| `make stop` | Stop backend + frontend (oracle-free untouched) |
| `make restart` | `stop` then `start` |
| `make logs` | Tail backend + frontend logs (`LOGS_SERVICE=backend\|frontend`, `FOLLOW=1`) |
| `make backup-check` | Read-only: secondary-copy coverage + real RMAN retention candidates (never deletes) |
| `make credentials` | Which `.env` credentials are set (values never shown) |
| `make clean-help` | Disk usage breakdown + exact safe reclaim commands (never deletes anything itself) |
| `make db-start` / `make db-stop` | Explicitly start/stop `oracle-free` (non-destructive; not part of `make start`/`stop`) |

## Triggering a real backup job

From the dashboard's Backups page, or directly:

```bash
scripts/backup/run_backup_job.sh archivelog           # or: level0, level1_differential, level1_cumulative
```

## Shutting down for the day

```bash
make stop          # backend + frontend only
# oracle-free is intentionally left running — see make db-stop if you
# want to stop it too (non-destructive: data persists in its volume)
```

## If something doesn't start

See `docs/troubleshooting.md` for the common failure modes this project
has actually hit (port conflicts, Docker memory limits, a stale
port-forward intercepting a port, Cron/macOS Full Disk Access) and how
each was actually diagnosed and fixed.
