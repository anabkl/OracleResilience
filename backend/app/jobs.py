"""Predefined, parameterized backup job triggers — never a generic
shell/SQL/RMAN execution endpoint (CLAUDE.md rule 6). The only thing the
API can ever run is scripts/backup/run_backup_job.sh, and only with one
of the four fixed job-type arguments below; nothing from the request body
ever reaches a shell command line.

Jobs run as a background OS subprocess (they take real minutes — the
RMAN backup + SHA-256-verified secondary sync), tracked in-memory so the
dashboard can poll status without blocking the request. This is
intentionally a single-process, single-operator tool (see security.py) —
an in-memory tracker is adequate and avoids introducing a second stateful
service for a lab-scale project.
"""
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum

from app.config import settings


class JobType(str, Enum):
    archivelog = "archivelog"
    level1_differential = "level1_differential"
    level1_cumulative = "level1_cumulative"
    level0 = "level0"


@dataclass
class JobRun:
    run_id: str
    job_type: JobType
    status: str = "running"  # running | success | failed
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    exit_code: int | None = None
    stdout_tail: str = ""


_runs: dict[str, JobRun] = {}
_lock = threading.Lock()


def _execute(run: JobRun) -> None:
    try:
        proc = subprocess.run(
            [str(settings.run_backup_job_script), run.job_type.value],
            cwd=settings.run_backup_job_script.parents[2],
            capture_output=True,
            text=True,
            timeout=1800,
        )
        with _lock:
            run.exit_code = proc.returncode
            run.status = "success" if proc.returncode == 0 else "failed"
            run.stdout_tail = "\n".join((proc.stdout + proc.stderr).splitlines()[-40:])
            run.finished_at = time.time()
    except subprocess.TimeoutExpired:
        with _lock:
            run.status = "failed"
            run.stdout_tail = "Job exceeded 30-minute timeout and was aborted."
            run.finished_at = time.time()


def start_job(job_type: JobType) -> JobRun:
    run = JobRun(run_id=str(uuid.uuid4()), job_type=job_type)
    with _lock:
        _runs[run.run_id] = run
    thread = threading.Thread(target=_execute, args=(run,), daemon=True)
    thread.start()
    return run


def get_job(run_id: str) -> JobRun | None:
    with _lock:
        return _runs.get(run_id)


def list_recent_runs(limit: int = 20) -> list[JobRun]:
    with _lock:
        return sorted(_runs.values(), key=lambda r: r.started_at, reverse=True)[:limit]
