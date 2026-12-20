import json

from fastapi import APIRouter, Depends, HTTPException

from app.config import settings
from app.security import require_auth

router = APIRouter(prefix="/api/dr-lab", tags=["dr-lab"], dependencies=[Depends(require_auth)])

# Deliberately no POST/trigger endpoint here. CLAUDE.md rule 8: destructive
# recovery operations always require explicit confirmation + isolation
# verification, done by a human (or Claude, supervised) stopping
# oracle-free, bringing up db-recovery, and watching each step — not a
# button in a dashboard that a stray click could fire. This router only
# ever serves the real, already-executed results from
# docs/runbooks/05-disaster-recovery-lab.md, structured as JSON.


@router.get("/scenarios")
def dr_lab_scenarios() -> dict:
    path = settings.dr_lab_results_path
    if not path.exists():
        return {
            "available": False,
            "message": "No data available — the DR Lab has not been executed yet.",
        }
    data = json.loads(path.read_text())
    data["available"] = True

    # The real, numerical RPO measurement (scripts/data/measure_rpo.py) is
    # its own evidence file, refreshed independently of the DR Lab scenario
    # results — merge it in read-only rather than duplicating it by hand
    # into dr_lab_results.json every time it's re-run.
    rpo_path = settings.rpo_measurement_path
    data["rpo_measurement"] = json.loads(rpo_path.read_text()) if rpo_path.exists() else None
    return data
