import json

from fastapi import APIRouter, Depends, HTTPException

from app.config import settings
from app.jobs import JobType, get_job, list_recent_runs, start_job
from app.security import require_auth

router = APIRouter(prefix="/api/backups", tags=["backups"], dependencies=[Depends(require_auth)])


@router.get("/history")
def job_history(limit: int = 50) -> list[dict]:
    """Real executed job history from evidence/metrics/job_history.jsonl —
    never a placeholder; if the file doesn't exist yet, returns an empty
    list (CLAUDE.md rule 5: show "no data available", never fake data)."""
    path = settings.job_history_path
    if not path.exists():
        return []
    lines = path.read_text().splitlines()
    entries = [json.loads(line) for line in lines if line.strip()]
    return entries[-limit:][::-1]


@router.post("/jobs")
def trigger_job(job_type: JobType) -> dict:
    run = start_job(job_type)
    return {"run_id": run.run_id, "job_type": run.job_type.value, "status": run.status}


@router.get("/jobs/recent")
def recent_runs() -> list[dict]:
    return [
        {
            "run_id": r.run_id,
            "job_type": r.job_type.value,
            "status": r.status,
            "started_at": r.started_at,
            "finished_at": r.finished_at,
            "exit_code": r.exit_code,
        }
        for r in list_recent_runs()
    ]


@router.get("/jobs/{run_id}")
def job_status(run_id: str) -> dict:
    run = get_job(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Unknown run_id")
    return {
        "run_id": run.run_id,
        "job_type": run.job_type.value,
        "status": run.status,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "exit_code": run.exit_code,
        "stdout_tail": run.stdout_tail,
    }
