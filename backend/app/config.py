"""Env-driven settings for the FastAPI backend. No hardcoded values — see
CLAUDE.md rule 7 and the repo-wide "config via .env" convention. Loaded
from the repo-root .env (never committed), falling back to real
environment variables when running inside a container.
"""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    oracle_container_name: str = "oracle-free"
    oracle_host_port: int = 1521
    oracle_pdb_name: str = "FREEPDB1"
    oracle_cdb_service_name: str = "FREE"

    resilience_monitor_user: str
    resilience_monitor_password: str

    api_auth_username: str
    api_auth_password: str

    backup_secondary_path: str = "./backups/secondary"

    @property
    def monitor_dsn(self) -> str:
        return f"localhost:{self.oracle_host_port}/{self.oracle_pdb_name}"

    @property
    def monitor_dsn_cdb_root(self) -> str:
        """Backup-piece metadata (V$BACKUP_PIECE and friends) is recorded
        at the CDB level — this project backs up the whole container
        database, not PDB-granular pieces — and a session connected to
        the FREEPDB1 *service* only sees a subset of those rows, even via
        CONTAINERS(), confirmed live on 2026-12-15 (23 rows from FREEPDB1
        vs 70 from this root connection for the identical account and
        query). Any query against backup-catalog views must use this DSN,
        never monitor_dsn. See
        docs/runbooks/12-uncataloged-pieces-investigation.md."""
        return f"localhost:{self.oracle_host_port}/{self.oracle_cdb_service_name}"

    @property
    def job_history_path(self) -> Path:
        return REPO_ROOT / "evidence" / "metrics" / "job_history.jsonl"

    @property
    def dr_lab_results_path(self) -> Path:
        return REPO_ROOT / "evidence" / "metrics" / "dr_lab_results.json"

    @property
    def rpo_measurement_path(self) -> Path:
        return REPO_ROOT / "evidence" / "metrics" / "rpo_measurement.json"

    @property
    def secondary_dir(self) -> Path:
        relative = Path(self.backup_secondary_path)
        if relative.is_absolute():
            return relative
        return (REPO_ROOT / relative).resolve()

    @property
    def secondary_manifest_path(self) -> Path:
        return self.secondary_dir / "manifest.json"

    @property
    def secondary_verify_report_path(self) -> Path:
        return self.secondary_dir / "verify_report.json"

    @property
    def run_backup_job_script(self) -> Path:
        return REPO_ROOT / "scripts" / "backup" / "run_backup_job.sh"


settings = Settings()
