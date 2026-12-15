# OracleResilience backend

FastAPI, read-only Oracle monitoring + a fixed set of predefined, parameterized
backup job triggers. See `../CLAUDE.md` rule 6 and
`../docs/architecture/architecture.md`'s security section for the rules this
code is written to satisfy — no SYSDBA, no Docker socket, no generic
SQL/shell/RMAN execution exposed here.

## Why this runs on the host, not in a container

Triggering a real backup job needs `docker exec`/`docker cp` access to
`oracle-free`. Giving a containerized backend that access means mounting the
Docker socket into it — which the project's own security rule forbids. So the
backend runs on the host via its own venv, the same way every other script in
this repo reaches `oracle-free`. All *Oracle* access from this code is pure
SQL via the read-only `C##RESILIENCE_MONITOR` account; the one job-trigger
endpoint is the only place that shells out, and only to one fixed script with
one of four fixed arguments — never anything from the request body.

## Running it

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8001
```

Requires `oracle-free` running and `.env` (repo root) populated — see
`.env.example`. Note the chosen port: 8000 is avoided because on this
project's dev machine a stale Docker port-forward was already bound to the
IPv6 wildcard on that port, and since `localhost` resolves to `::1` before
`127.0.0.1`, requests silently went to Docker's proxy instead of this API
(a real bug hit and fixed while first testing the dashboard — see
`docs/runbooks/06-dashboard.md`). Pick whatever port is actually free on your
machine and keep the frontend's `NEXT_PUBLIC_API_BASE_URL` in sync; using an
explicit `127.0.0.1` there (not `localhost`) avoids the ambiguity entirely.

## Auth

Single HTTP Basic credential pair (`API_AUTH_USERNAME`/`API_AUTH_PASSWORD` in
`.env`) — deliberately the simplest thing that isn't "no auth at all" for a
lab-scale, single-operator tool. Not a multi-tenant user model.
