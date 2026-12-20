# Local state inventory — what `git clone` does NOT restore

This project's own stated goal (per the 2026-12-20 request) is to be
safely removable from this machine and clonable again later without
losing anything that matters. This document is the actual accounting:
every piece of local state, classified as **reproducible** (clone +
`make setup` rebuilds it), **irreplaceable** (real data/evidence that
no command regenerates), or **sensitive** (must never leave this
machine unencrypted, and never go to GitHub).

Real, measured sizes below are from `make clean-help`
(`scripts/setup/cleanup_inventory.sh`), run 2026-12-20.

## Reproducible — safe to delete, `make setup` rebuilds them

| Item | Size | Rebuilt by |
|---|---|---|
| `frontend/node_modules` | 491 MB | `npm install` (`make setup`) |
| `frontend/.next` | 109 MB | `npm run build` / `npm run dev` |
| `.venv` | 46 MB | `make setup` |
| `backend/.venv` | 73 MB | `make setup` |
| `.run/` (PID files, dev logs) | ~8 KB | `make start` |
| The insurance schema's **synthetic data itself** | — | `generate_synthetic_data.py` (deterministic target row counts, not deterministic content — see limitation below) |

**Limitation:** re-running `generate_synthetic_data.py` from scratch
produces a dataset with the same *shape* (row counts, referential
structure) but not byte-identical rows (random names/dates/amounts) —
so a specific historical client/policy row is not reproducible by
clone + setup alone. This matters only if you need to reproduce an
exact prior demo, not for normal development.

## Irreplaceable — real data and evidence, no command regenerates these

| Item | Size | Why it's irreplaceable |
|---|---|---|
| `backups/secondary/` | **10 GB** | Real, SHA-256-verified RMAN backup pieces. Re-running a backup job produces *new* pieces, not these specific ones — if you need to restore to a point in time these pieces cover, there is no substitute. |
| Primary RMAN backups inside `oracle-free`'s container filesystem (`/opt/oracle/oracleresilience_backups/primary`) | **11 GB** | Same reasoning — these live inside the container, not a bind mount, so stopping/removing the container risks losing them (removal, not stop — see `docs/decisions/0003-*.md`). |
| `oracle-free`'s own Docker volume (the actual database files: tablespaces, redo logs, controlfile) | not measured here (out of this project's scope — pre-existing coursework volume) | This is the user's own pre-existing coursework database (`HR`, `LAB_OWNER`, `LAB_READER`, `TESTUSER`, `PDBADMIN` schemas) plus the insurance schema. **This project never creates or deletes this volume** (CLAUDE.md rule 2) — but removing it yourself, outside this project, would be real, permanent data loss with no backup held by this project for the pre-existing coursework schemas specifically. |
| `evidence/` (logs, metrics, retention records) | 92 KB | Real, timestamped command output and measurements backing every claim in the runbooks and the final report — not regenerable after the fact (the whole point is that it was captured *when the real test ran*). |
| `evidence/retention/candidates_*.json` | (included above) | Real RMAN `REPORT OBSOLETE` snapshots — historical record of what was actually eligible for deletion at a point in time. |
| Local, un-pushed Cron installation state (`crontab -l`, if ever actually installed per `docs/runbooks/07-cron-validation.md`) | n/a | Machine-specific OS state, not tracked in Git by design. |
| `docs/` content not yet committed/pushed to the `fix/dashboard-auth-and-hardening` branch | varies | Anything written locally and not yet pushed is only on this machine. |

## Sensitive — must never leave this machine unencrypted, never go to GitHub

| Item | Where | Handling |
|---|---|---|
| `.env` (real credentials: `BACKUP_OPERATOR_PASSWORD`, `RESILIENCE_MONITOR_PASSWORD`, `APP_SCHEMA_PASSWORD`, `ORACLE_RECOVERY_PASSWORD`, `API_AUTH_PASSWORD`, `API_SECRET_KEY`, and now `ORACLE_STANDALONE_SYS_PASSWORD` if Mode B was used) | repo root, gitignored | Never commit. If you need to preserve it for a future session on a *different* machine, encrypt it first (e.g. `age`/`gpg`) — never copy the plaintext file to cloud storage. |
| `oracle-free`'s own SYS/SYSTEM password | never read or stored by this project at all (CLAUDE.md rule 7) | Nothing to export — this project genuinely never has it in the first place, except the one historical incident already covered in `docs/runbooks/13-sys-credential-rotation.md`. |
| `evidence/cron_backups/*.bak` | repo-local, gitignored (crontab backups taken before any install) | Contains your full personal crontab (may include unrelated jobs) — treat as sensitive, don't publish. |

## Real check for a safe external export destination (2026-12-20)

Before proposing any export, actually checked this machine for somewhere
with enough free space to hold the ~21 GB of irreplaceable backup data:

```
/Volumes/Untitled   → same physical disk as /, 3.5 GB available
iCloud Drive         → same physical disk as /, 3.5 GB available
```

**Result: no safe destination with adequate free space was found on
this machine.** Both the mounted "Untitled" volume and iCloud Drive
resolve back to the same ~3.5 GB-free boot disk — neither is real
additional capacity. Exporting 21 GB anywhere local would either fail
outright or push this machine below a safe disk-space floor mid-copy.

**Per the explicit instruction not to create another large local
archive when there is insufficient disk space, and to mark local
removal as blocked when there is no safe external destination:
local removal of `backups/secondary/` and the in-container primary
backups is BLOCKED until you supply a real external destination** — a
physically separate external drive, a NAS, or a cloud storage account
with real free capacity (not synced back to this same disk). This is a
decision only you can make; nothing has been deleted or archived
locally in the meantime.

## Recommended export procedure, once a real destination exists

```bash
# 1. Generate a manifest with checksums (safe — read-only, no copying yet)
find backups/secondary -type f -exec shasum -a 256 {} \; > /tmp/secondary-manifest-$(date +%Y%m%d).sha256

# 2. Copy to the destination (adjust path to your real external drive/mount)
rsync -av --progress backups/secondary/ /Volumes/<your-real-external-drive>/OracleResilience-backups-secondary/

# 3. Verify the copy against the manifest from step 1
cd /Volumes/<your-real-external-drive>/OracleResilience-backups-secondary/
shasum -a 256 -c /tmp/secondary-manifest-*.sha256

# 4. For the primary copy inside oracle-free, export via docker cp first:
docker cp oracle-free:/opt/oracle/oracleresilience_backups/primary /tmp/primary-export
# then repeat steps 1-3 against /tmp/primary-export, and delete /tmp/primary-export
# once verified on the external destination (it's a scratch copy on this
# disk — don't leave it there if disk space is tight).
```

If the destination supports encryption at rest (most external drives
and all reputable cloud providers do, or can be layered with `age`/
`gpg -c` before upload), use it — this data proves real recovery
behavior but isn't itself meant to be public.

## Bottom line for "can I remove the local directory"

- **Code, docs, configuration**: fully reproducible from
  `git clone` + `make setup` once the current branch is pushed (it is —
  `fix/dashboard-auth-and-hardening`, PR #1).
- **The synthetic dataset's exact rows, `evidence/`, and the real
  RMAN backup pieces**: not reproducible, and as of this check, **not
  yet safely exported anywhere** — removing the local directory today
  would permanently lose them. Do not remove it until either (a) you
  complete the export procedure above with a real external destination,
  or (b) you've decided you don't need to keep this specific evidence
  (the already-committed runbooks quote the real numbers/results, so
  the *claims* survive even if the raw evidence files don't — only you
  can decide if that's sufficient for your purposes).
