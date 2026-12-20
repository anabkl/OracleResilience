# Mode B — standalone, from-scratch Oracle install

OracleResilience supports two ways to get a database to work against:

- **Mode A** (the default, see ADR-0003): reuse an existing `oracle-free`
  container — this is how the project has been developed and validated,
  and is what `make setup` / `scripts/setup/setup.sh` does.
- **Mode B** (this document): a complete, isolated, from-scratch Oracle
  instance for anyone who does **not** already have `oracle-free` —
  `scripts/setup/setup_standalone.sh`.

## Isolation

Mode B never shares a name, network, port, or volume with Mode A:

| | Mode A (`oracle-free`) | Mode B (`db-standalone`) |
|---|---|---|
| Container | `oracle-free` (pre-existing, not created by this project) | `oracleresilience-db-standalone` |
| Compose profile | n/a (not managed by this project's Compose file) | `standalone` |
| Network | n/a | `oracleresilience-standalone-net` |
| Volume | pre-existing, not managed here | `oracleresilience_db_standalone_data` |
| Host port | 1521 (shared with your other Oracle use) | 1525 by default (`ORACLE_STANDALONE_HOST_PORT`) |
| SYS password | never read or stored by this project (rule 7) | generated once by `setup_standalone.sh`, stored only in local `.env` |

The same image (`gvenzl/oracle-free`, already pulled for Mode A) is
reused — Mode B never pulls a second multi-GB image.

## Why it refuses to run alongside oracle-free

`scripts/setup/setup_standalone.sh` checks `docker ps` and **exits
immediately** if `oracle-free` is already running — this machine's Docker
Desktop VM has a documented ~3.83 GiB memory ceiling
(`docs/architecture/environment.md`), and this project's own `db-recovery`
sandbox already follows the same one-primary-at-a-time discipline for DR
Lab drills. Running two Oracle instances at once here risks an OOM kill
of one or both. If you genuinely need both running (e.g. on a machine
with more RAM), remove that guard deliberately — it is not enforced by
Docker itself, only by this script.

## What it actually does

Reuses every Mode-A script unchanged — the whole stack
(`apply_schema.sh`, `run_rman.sh`, `generate_synthetic_data.sh`, the
account-creation scripts, `sync_secondary.py`, etc.) already reads
`ORACLE_CONTAINER_NAME`/`ORACLE_HOST_PORT` from the environment rather
than hardcoding `oracle-free` — `setup_standalone.sh` just exports those
two variables pointing at `db-standalone` before calling them. The one
piece of shared infrastructure this required a real fix for:
`scripts/lib/common.sh`'s `load_env()` used to unconditionally
`source .env`, which would clobber an already-exported override with
.env's own Mode-A default — `load_env()` now preserves a pre-exported
`ORACLE_CONTAINER_NAME`/`ORACLE_HOST_PORT` across that `source`.

Steps, in order: start `db-standalone` → wait for Oracle's own
`DATABASE IS READY TO USE!` log line (not just "sqlplus connects" — see
below) → create the two least-privilege accounts → enable ARCHIVELOG +
FRA → apply the insurance schema + RMAN persistent config + synthetic
dataset.

## Real issues found and fixed while building and testing this

This was tested for real against this project's own resource-constrained
Mac — `oracle-free` was stopped first (non-destructive), `db-standalone`
was brought up, fully initialized, and verified, then torn down and
`oracle-free` was restarted and reconfirmed healthy. Two real bugs were
caught in the process, not just imagined risks:

1. **A readiness check that only verified "sqlplus can connect" produced
   a false positive.** The listener can accept a connection and launch
   `sqlplus` while the instance itself is still mid-boot, which fails
   with `ORA-01034`. Fixed by polling for Oracle's own
   `DATABASE IS READY TO USE!` log line instead (confirmed present on
   every start, not just first boot) — applied to both
   `setup_standalone.sh` and `setup.sh`'s oracle-free-restart path.
2. **A missing `GRANT EXECUTE ON DBMS_FLASHBACK` surfaced for the first
   time.** `generate_synthetic_data.py` needs it for a precise SCN
   marker; it had apparently been granted by hand on the original
   `oracle-free` instance at some point before this project's own
   tracked DDL existed, so a from-scratch Mode B install hit
   `ORA-00904` the first time it ran the identical generator. Fixed by
   adding the grant to `database/users/01_grant_schema_quotas.sql`
   itself, so it's no longer an undocumented, unreproducible manual step
   — this fix also applies the next time Mode A's own schema is
   (re-)applied, even though Mode A didn't need it this session.

## Known limitation

RMAN backup/recovery scripts, the dashboard backend, and the DR Lab
scenarios have **not** been re-run end-to-end against `db-standalone` in
this same session — only setup (accounts, ARCHIVELOG/FRA, schema, RMAN
persistent config, synthetic data) was verified. They're expected to
work unchanged (every script is parameterized the same way verified
above), but that expectation has not been independently exercised here.
Tearing down `db-standalone` and bringing `oracle-free` back up was
prioritized over further Mode-B-specific testing, to minimize total time
with two sets of Oracle state in flux on this machine.
