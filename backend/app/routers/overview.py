from fastapi import APIRouter, Depends

from app.db import fetch_all, fetch_one
from app.security import require_auth

router = APIRouter(prefix="/api/overview", tags=["overview"], dependencies=[Depends(require_auth)])


@router.get("/database")
def database_status() -> dict:
    db = fetch_one("SELECT name, open_mode, log_mode, database_role FROM v$database")
    instance = fetch_one(
        "SELECT instance_name, status, version_full, archiver FROM v$instance"
    )
    return {"database": db, "instance": instance}


@router.get("/pdbs")
def pdb_status() -> list[dict]:
    return fetch_all("SELECT name, open_mode, restricted FROM v$pdbs ORDER BY name")


@router.get("/fra")
def fra_usage() -> dict:
    row = fetch_one(
        """
        SELECT name, space_limit, space_used, space_reclaimable, number_of_files
        FROM v$recovery_file_dest
        """
    )
    if not row:
        return {"configured": False}
    row["configured"] = True
    row["used_pct"] = round(100 * row["space_used"] / row["space_limit"], 2) if row["space_limit"] else None
    return row


@router.get("/tablespaces")
def tablespace_usage() -> list[dict]:
    return fetch_all(
        """
        SELECT tablespace_name,
               ROUND(SUM(bytes) / 1024 / 1024, 1) AS size_mb
        FROM dba_data_files
        GROUP BY tablespace_name
        ORDER BY tablespace_name
        """
    )
