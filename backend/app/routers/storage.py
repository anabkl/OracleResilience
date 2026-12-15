import json

from fastapi import APIRouter, Depends

from app.config import settings
from app.db import fetch_one
from app.security import require_auth

router = APIRouter(prefix="/api/storage", tags=["storage"], dependencies=[Depends(require_auth)])


@router.get("/secondary")
def secondary_copy_status() -> dict:
    """Real SHA-256-verified secondary-copy manifest — see
    scripts/backup/sync_secondary.py. Never fabricated; "no data" if the
    manifest doesn't exist yet."""
    path = settings.secondary_manifest_path
    if not path.exists():
        return {"available": False, "pieces": []}
    manifest = json.loads(path.read_text())
    manifest["available"] = True
    return manifest


@router.get("/primary-size")
def primary_backup_size() -> dict:
    """Total primary backup storage used, from RMAN's own catalog
    (V$BACKUP_PIECE) via the read-only monitor account — intentionally
    pure SQL, never a `docker exec`/shell call: CLAUDE.md rule 6 forbids
    a Docker socket in any app container, and the backend may run
    containerized, so it must never depend on one."""
    row = fetch_one(
        "SELECT NVL(SUM(bytes), 0) AS total_bytes, COUNT(*) AS piece_count "
        "FROM v$backup_piece WHERE status = 'A'"
    )
    return {"available": True, **(row or {"total_bytes": 0, "piece_count": 0})}
