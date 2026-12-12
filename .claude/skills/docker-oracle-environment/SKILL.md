---
name: docker-oracle-environment
description: Create or modify OracleResilience's Docker Compose environment (primary Oracle Free container, on-demand recovery container, volumes, networks, ports, resource limits). Use before touching docker-compose.yml, docker/, or anything that starts/stops Oracle containers for this project.
---

# Docker + Oracle Environment Rules for OracleResilience

This project runs on a constrained Mac: Docker Desktop VM capped at ~3.83 GiB, ~20 GB free disk, and the user already runs a separate `oracle-free` container (port 1521, used for university labs, **not part of this project**) that cannot run concurrently with this project's Oracle container. Full detail: `docs/architecture/environment.md` and `docs/decisions/0001-coexistence-with-existing-oracle-free-container.md`.

## Hard rules

1. Never `docker stop/rm/start` the container named `oracle-free`, and never touch its volumes or image, without asking the user first — every single time, not just once. It belongs to a different, unrelated use of their machine.
2. OracleResilience's primary DB container binds host port **1522** (never 1521). The on-demand recovery container binds **1523**.
3. The recovery container is defined under a Compose **profile** (e.g. `profiles: ["recovery"]`) so a bare `docker compose up` never starts it. It is only brought up explicitly for Disaster Recovery Lab scenarios, and torn down afterward.
4. Named volumes are project-scoped and prefixed (e.g. `oracleresilience_db_primary_data`, `oracleresilience_backup_primary`, `oracleresilience_backup_secondary`) — never reuse or reference a volume belonging to another project.
5. No Docker socket (`/var/run/docker.sock`) is ever mounted into the backend or frontend containers.
6. Reuse the already-pulled `gvenzl/oracle-free` image (confirmed present locally) rather than pulling a second multi-GB image, unless a version mismatch requires otherwise — if so, document why in a new ADR.
7. Before running `docker compose up`, remind the user to confirm `oracle-free` is currently stopped (or check with `docker ps` yourself, read-only) — do not assume.

## Resource sizing guidance

- Set a memory limit on the primary Oracle container (e.g. `mem_limit` / Compose `deploy.resources.limits.memory`) low enough to leave headroom in the 3.83 GiB VM ceiling for the backend/frontend containers running alongside it, but high enough that Oracle doesn't fail to start (2 GiB is typically a practical floor for Oracle Free).
- Keep datafile/FRA/dataset sizes small by default (see `.env.example` `DATASET_SIZE_*`, `FRA_SIZE_GB`) — this is a documented lab-scale limitation, not an oversight; state it plainly in the report rather than silently undersizing something meant to look production-scale.
- Health checks should poll Oracle's actual listener/SQL readiness (not just "container running") before dependent services (backend, scheduler) are considered ready.

## When starting work each session

1. Read-only check: `docker ps` to see what's currently running and confirm no conflict before bringing up OracleResilience services.
2. If `oracle-free` is running and the task needs OracleResilience's Oracle container, stop and tell the user, asking them to stop it — do not do it yourself.
