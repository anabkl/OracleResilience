#!/usr/bin/env python3
"""OracleResilience — safe retention cleanup for the secondary backup
copy. The secondary copy (scripts/backup/sync_secondary.py) only ever
adds pieces, never removes any — it's a trust boundary, not a mirror of
primary's lifecycle. That's why it legitimately grows past primary's own
reported size over time (see the Storage dashboard's "coverage" panel).
Left unmanaged forever, it eventually exhausts host disk.

This script never invents its own idea of "old enough to delete." It
mirrors a decision RMAN itself has *already made*: a piece is a
candidate only if it no longer appears in RMAN's own catalog
(`V$BACKUP_PIECE WHERE status='A'`) — the authoritative record of what
RMAN currently considers valid and needed for the configured 7-day
recovery window (`docs/architecture/rpo-rto-targets.md`).

**Why this queries the catalog and not primary's physical directory**
(an earlier version of this script did the latter): investigating this
during a validation pass found that without a dedicated RMAN recovery
catalog (correctly avoided here for a lab-scale resource budget — see
docs/architecture/environment.md), the controlfile's own circular
backup-record bookkeeping can silently age a piece's record out of
`V$BACKUP_PIECE` under write pressure from this project's 15-minute
archivelog cadence, well before `DELETE OBSOLETE`/`EXPIRED` ever gets a
chance to act on it — so the physical file on primary becomes an orphan
RMAN no longer even knows to try deleting. Comparing secondary against
primary's physical directory listing would therefore never flag these
orphans (the file is still sitting right there), permanently
under-cleaning secondary too. Comparing against the catalog instead
correctly treats "RMAN no longer tracks this piece at all" as the
removal signal, regardless of whether the orphaned file happens to still
exist on primary. See docs/runbooks/11-storage-dashboard-hardening.md
for the full writeup of this finding.

Safety model (non-negotiable, per the brief's explicit "require my
approval before deleting anything"):
  - DEFAULT MODE IS DRY RUN. This script never deletes unless the
    caller explicitly passes --delete, every single time it's run. There
    is no "remember my choice" / no cron wiring for this at all — it is
    a manual, human-reviewed operation only.
  - Even with --delete, it only ever removes files whose catalog record
    is absent right now, recomputed fresh at run time, never cached.

Usage:
  scripts/backup/retention_secondary.py             # dry run, report only
  scripts/backup/retention_secondary.py --delete    # actually remove candidates
"""
import json
import os
import subprocess
import sys
import time

CONTAINER = os.environ.get("ORACLE_CONTAINER_NAME", "oracle-free")
PDB_NAME = os.environ.get("ORACLE_PDB_NAME", "FREEPDB1")
HOST_PORT = os.environ.get("ORACLE_HOST_PORT", "1521")
MONITOR_USER = os.environ["RESILIENCE_MONITOR_USER"]
MONITOR_PASSWORD = os.environ["RESILIENCE_MONITOR_PASSWORD"]
SECONDARY_PATH = os.environ["BACKUP_SECONDARY_PATH"]
MANIFEST_PATH = os.path.join(SECONDARY_PATH, "manifest.json")


def list_catalog_pieces() -> set[str]:
    """Basenames of every backup piece RMAN's own catalog currently
    considers available (status='A') — the authoritative "still
    needed" signal, queried read-only via the monitoring account."""
    sql = "SET PAGESIZE 0 FEEDBACK OFF HEADING OFF\nSELECT handle FROM v$backup_piece WHERE status='A';\nEXIT;\n"
    result = subprocess.run(
        ["docker", "exec", "-i", CONTAINER, "sqlplus", "-s",
         f"{MONITOR_USER}/{MONITOR_PASSWORD}@localhost:{HOST_PORT}/{PDB_NAME}"],
        input=sql, capture_output=True, text=True, check=True,
    )
    return {os.path.basename(line.strip()) for line in result.stdout.splitlines() if line.strip()}


def main() -> int:
    delete = "--delete" in sys.argv[1:]

    if not os.path.exists(MANIFEST_PATH):
        print(f"[retention] no manifest at {MANIFEST_PATH} — nothing to do.")
        return 0

    with open(MANIFEST_PATH) as f:
        manifest: dict = json.load(f)

    in_catalog = list_catalog_pieces()
    candidates = {name: entry for name, entry in manifest.items() if name not in in_catalog}

    if not candidates:
        print("[retention] every secondary piece still has a live entry in RMAN's "
              "catalog — nothing is a retention candidate.")
        return 0

    total_bytes = sum(e.get("size_bytes", 0) for e in candidates.values())
    print(f"[retention] {len(candidates)} piece(s) on secondary no longer tracked in "
          f"RMAN's catalog (status='A') — {total_bytes / 1024 / 1024:.1f} MB total:")
    for name, entry in sorted(candidates.items()):
        synced_at = entry.get("synced_at", "unknown")
        size_mb = entry.get("size_bytes", 0) / 1024 / 1024
        print(f"  {name}  ({size_mb:.1f} MB, synced {synced_at})")

    if not delete:
        print(f"\n[retention] DRY RUN — nothing deleted. Review the list above, then "
              f"re-run with --delete to actually remove these {len(candidates)} file(s) "
              f"({total_bytes / 1024 / 1024:.1f} MB) and their manifest entries.")
        return 0

    removed = 0
    freed_bytes = 0
    for name, entry in candidates.items():
        path = os.path.join(SECONDARY_PATH, name)
        try:
            if os.path.exists(path):
                os.remove(path)
            del manifest[name]
            removed += 1
            freed_bytes += entry.get("size_bytes", 0)
        except OSError as e:
            print(f"[retention] failed to remove {name}: {e}", file=sys.stderr)

    tmp_path = MANIFEST_PATH + ".tmp"
    with open(tmp_path, "w") as f:
        json.dump(manifest, f, indent=2, sort_keys=True)
    os.replace(tmp_path, MANIFEST_PATH)

    print(f"\n[retention] removed {removed} piece(s), freed {freed_bytes / 1024 / 1024:.1f} MB. "
          f"Manifest updated at {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
