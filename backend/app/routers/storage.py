import json
import os
import shutil

from fastapi import APIRouter, Depends

from app.config import settings
from app.db import fetch_all_cdb_root, fetch_one_cdb_root
from app.security import require_auth

router = APIRouter(prefix="/api/storage", tags=["storage"], dependencies=[Depends(require_auth)])

# Host disk warning thresholds, in bytes. Chosen against the ~20 GB disk
# budget documented in docs/architecture/environment.md — "warn" leaves
# enough headroom for one more Level 0 (observed ~2.2 GB) plus several
# incrementals before actually running out; "critical" is "a single more
# full backup could fail mid-write."
DISK_WARN_BYTES = 5 * 1024 * 1024 * 1024
DISK_CRITICAL_BYTES = 2 * 1024 * 1024 * 1024


@router.get("/secondary")
def secondary_copy_status() -> dict:
    """Real SHA-256-verified secondary-copy manifest — see
    scripts/backup/sync_secondary.py. Never fabricated; "no data" if the
    manifest doesn't exist yet.

    `fresh_verification` is a distinct claim from each piece's own
    `verified` flag: the per-piece flag means "checksum matched when this
    piece was first copied" (scripts/backup/sync_secondary.py, at sync
    time, potentially days ago); `fresh_verification` means "an
    independent re-hash of every file actually on disk right now matched
    the manifest" (scripts/backup/verify_secondary.py) — conflating the
    two in the UI was a real gap flagged during user testing. `null` if
    that re-verification has never been run."""
    path = settings.secondary_manifest_path
    if not path.exists():
        return {"available": False, "pieces": [], "fresh_verification": None}
    manifest = json.loads(path.read_text())
    manifest["available"] = True
    report_path = settings.secondary_verify_report_path
    manifest["fresh_verification"] = json.loads(report_path.read_text()) if report_path.exists() else None
    return manifest


@router.get("/primary-size")
def primary_backup_size() -> dict:
    """Total primary backup storage used, from RMAN's own catalog via the
    read-only monitor account — intentionally pure SQL, never a `docker
    exec`/shell call: CLAUDE.md rule 6 forbids a Docker socket in any app
    container, and the backend may run containerized, so it must never
    depend on one.

    Uses CONTAINERS(V$BACKUP_PIECE) over the CDB-root connection, not a
    plain V$BACKUP_PIECE query over the PDB connection: this project
    backs up the whole container database, and a PDB-scoped session
    (even via CONTAINERS()) only sees a fraction of the real catalog —
    confirmed live, 23 rows vs. the true 70. See
    docs/runbooks/12-uncataloged-pieces-investigation.md and
    app.config.Settings.monitor_dsn_cdb_root."""
    row = fetch_one_cdb_root(
        "SELECT NVL(SUM(bytes), 0) AS total_bytes, COUNT(*) AS piece_count "
        "FROM containers(v$backup_piece) WHERE status = 'A'"
    )
    return {"available": True, **(row or {"total_bytes": 0, "piece_count": 0})}


@router.get("/coverage")
def secondary_coverage() -> dict:
    """Real backup-coverage and integrity indicators, replacing the raw
    "secondary bytes / primary bytes" percentage — which is a meaningless
    (even misleading) number: secondary legitimately accumulates every
    piece ever synced, including ones RMAN has since pruned from primary
    under its own retention policy, so secondary routinely and correctly
    exceeds primary's current size. What actually matters is coverage:
    does every piece primary currently considers valid also have a
    verified copy in secondary?

    IMPORTANT — what this number does and does not prove: "fully
    covered" means every piece RMAN's catalog currently lists as
    available also has a verified secondary copy. It is not proof that
    the full 7-day recovery window is actually coverable — a piece can
    be fully covered on both sides and still be insufficient if, for
    example, a required archived log was never successfully backed up at
    all (so it would never appear here either). Treat this as "nothing
    we know about is missing," not "recovery is guaranteed." See
    docs/runbooks/11-storage-dashboard-hardening.md and
    docs/runbooks/12-uncataloged-pieces-investigation.md."""
    rows = fetch_all_cdb_root("SELECT handle, bytes FROM containers(v$backup_piece) WHERE status = 'A'")
    primary_names = {os.path.basename(r["handle"]): r["bytes"] for r in rows}

    manifest_path = settings.secondary_manifest_path
    manifest: dict = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}

    covered = [n for n in primary_names if manifest.get(n, {}).get("verified")]
    missing_from_secondary = [n for n in primary_names if n not in manifest]
    secondary_only = [n for n in manifest if n not in primary_names]

    return {
        "primary_piece_count": len(primary_names),
        "covered_count": len(covered),
        "missing_from_secondary": sorted(missing_from_secondary),
        "secondary_only_count": len(secondary_only),
        "secondary_only_bytes": sum(manifest[n].get("size_bytes", 0) for n in secondary_only),
        "fully_covered": len(missing_from_secondary) == 0 and len(primary_names) > 0,
        "coverage_caveat": "Measures piece-presence only, never treat as proof of complete "
                            "recovery-window coverage.",
    }


@router.get("/disk")
def host_disk_space() -> dict:
    """Real available host disk space on the secondary backup volume —
    a live `shutil.disk_usage()` stat call, not the static ~20 GB budget
    documented in docs/architecture/environment.md. Pure filesystem stat,
    no Docker socket or shell-out involved (CLAUDE.md rule 6)."""
    path = settings.secondary_dir
    path.mkdir(parents=True, exist_ok=True)
    usage = shutil.disk_usage(path)
    if usage.free < DISK_CRITICAL_BYTES:
        level = "critical"
    elif usage.free < DISK_WARN_BYTES:
        level = "warn"
    else:
        level = "ok"
    return {
        "total_bytes": usage.total,
        "used_bytes": usage.used,
        "free_bytes": usage.free,
        "level": level,
        "warn_threshold_bytes": DISK_WARN_BYTES,
        "critical_threshold_bytes": DISK_CRITICAL_BYTES,
    }
