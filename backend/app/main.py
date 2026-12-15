"""OracleResilience dashboard API — read-only Oracle monitoring + a fixed
set of predefined, parameterized, authenticated job triggers. See
CLAUDE.md rule 6: no SYSDBA, no Docker socket, no generic SQL/shell/RMAN
execution exposed here. Runs on the host (not containerized) via the
project venv, the same way every other script in this repo reaches
oracle-free — see docs/architecture/architecture.md's backend note.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.db import close_pool, init_pool
from app.routers import backups, dr_lab, overview, storage


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_pool()
    yield
    close_pool()


app = FastAPI(title="OracleResilience Dashboard API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
    allow_credentials=True,
)

app.include_router(overview.router)
app.include_router(backups.router)
app.include_router(storage.router)
app.include_router(dr_lab.router)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}
