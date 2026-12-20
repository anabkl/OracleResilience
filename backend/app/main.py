"""OracleResilience dashboard API — read-only Oracle monitoring + a fixed
set of predefined, parameterized, authenticated job triggers. See
CLAUDE.md rule 6: no SYSDBA, no Docker socket, no generic SQL/shell/RMAN
execution exposed here. Runs on the host (not containerized) via the
project venv, the same way every other script in this repo reaches
oracle-free — see docs/architecture/architecture.md's backend note.
"""
import logging
from contextlib import asynccontextmanager

import oracledb
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.db import close_pool, init_pool
from app.routers import backups, dr_lab, overview, storage

logger = logging.getLogger("oracleresilience")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_pool()
    yield
    close_pool()


app = FastAPI(title="OracleResilience Dashboard API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
    allow_credentials=True,
)

app.include_router(overview.router)
app.include_router(backups.router)
app.include_router(storage.router)
app.include_router(dr_lab.router)


@app.exception_handler(oracledb.Error)
def oracle_unavailable(request: Request, exc: oracledb.Error) -> JSONResponse:
    # Distinguishable from a 401 (bad credentials, raised by require_auth
    # before any route body runs) and from an unhandled 500 (an actual bug):
    # the caller authenticated fine, but Oracle itself is unreachable or
    # the query failed. The frontend shows this as "database unavailable",
    # never as "invalid credentials". The raw Oracle error (which can include
    # internal hostnames/DSNs) goes to the server log only, never to the
    # client — the frontend doesn't read an `error` field, confirmed unused.
    logger.warning("Oracle error on %s: %s", request.url.path, exc)
    return JSONResponse(
        status_code=503,
        content={"detail": "Oracle database unavailable"},
    )


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}
