"""Read-only Oracle access for the dashboard backend, via the
least-privilege C##RESILIENCE_MONITOR account (SELECT_CATALOG_ROLE +
CREATE SESSION only — see CLAUDE.md rule 6). Thin-mode python-oracledb,
same as the synthetic data generator — no Oracle Client install, no
SYSDBA credential anywhere near this process.
"""
from contextlib import contextmanager
from typing import Any, Iterator

import oracledb

from app.config import settings

_pool: oracledb.ConnectionPool | None = None


def init_pool() -> None:
    global _pool
    if _pool is None:
        _pool = oracledb.create_pool(
            user=settings.resilience_monitor_user,
            password=settings.resilience_monitor_password,
            dsn=settings.monitor_dsn,
            min=1,
            max=4,
            increment=1,
        )


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close(force=True)
        _pool = None


@contextmanager
def get_connection() -> Iterator[oracledb.Connection]:
    if _pool is None:
        init_pool()
    assert _pool is not None
    conn = _pool.acquire()
    try:
        yield conn
    finally:
        _pool.release(conn)


def fetch_all(sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(sql, params or {})
        columns = [col[0].lower() for col in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]


def fetch_one(sql: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
    rows = fetch_all(sql, params)
    return rows[0] if rows else None
