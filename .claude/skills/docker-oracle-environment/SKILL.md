---
name: docker-oracle-environment
description: Work with OracleResilience's Oracle environment — the reused `oracle-free` container plus the on-demand `db-recovery` Compose service (volumes, networks, ports, resource limits). Use before touching docker-compose.yml, docker/, scripts/db/, or anything that starts/stops Oracle containers for this project.
---

# Docker + Oracle Environment Rules for OracleResilience

This project runs on a constrained Mac: Docker Desktop VM capped at ~3.83 GiB, ~20 GB free disk. As of ADR-0003, **OracleResilience has no dedicated primary Oracle container**. It reuses the user's existing `oracle-free` container (their university coursework instance, port 1521) directly, now repurposed to also host the OracleResilience schema. The only Oracle container this project creates itself is `db-recovery`, used exclusively for Disaster Recovery Lab scenarios. Full detail: `docs/architecture/environment.md`, `docs/decisions/0001-*.md` (superseded posture), `docs/decisions/0003-*.md` (current reality).

## Hard rules

1. `oracle-free` is **not managed by this project's `docker-compose.yml`** — never add it as a service, never let any script `docker rm`/recreate it. All interaction is via `docker exec`/`docker cp` against the running container.
2. `oracle-free` has **no bind-mounted volumes** (`Mounts: []`, confirmed at ADR-0003 time) — its data lives only in the container's writable layer. Never assume you can mount a new host path into it; you cannot without recreating the container, which is explicitly off the table (would risk the user's existing coursework data: `HR` (10 tables), `LAB_OWNER` (1 table), `LAB_READER`, `TESTUSER`, `PDBADMIN`). All new files this project needs inside it (backup pieces, FRA) live under container-native paths created via `docker exec ... mkdir`.
3. The on-demand recovery container (`db-recovery`) binds host port **1523** and is defined under a Compose **profile** (`profiles: ["recovery"]`) so a bare `docker compose up` never starts it.
4. `oracle-free` and `db-recovery` should not run concurrently (combined memory exceeds the 3.83 GiB VM ceiling). Per ADR-0003 §8, Claude Code MAY stop and restart `oracle-free` autonomously for DR Lab work on this project now that it's part of OracleResilience (non-destructive, reversible) — but always announce it's happening, and never for any operation that is itself destructive/irreversible (those still require explicit confirmation).
5. No Docker socket (`/var/run/docker.sock`) is ever mounted into any service.
6. Reuse the already-pulled `gvenzl/oracle-free` image, pinned by digest, for `db-recovery` — same image as the one already running as `oracle-free`, avoiding a second multi-GB pull.
7. New objects created inside `oracle-free` (tablespaces, users, tables) must always be preceded by a dictionary check (`dba_tablespaces`, `dba_users`, `user_tables`) confirming no name collision with pre-existing coursework objects, and must never touch `HR`/`LAB_OWNER`/`LAB_READER`/`TESTUSER`/`PDBADMIN` or their data.

## Resource sizing guidance

- `db-recovery`'s memory limit: 2200m is a practical floor/ceiling for Oracle Free in this environment (see docker-compose.yml).
- Keep datafile/FRA/dataset sizes small by default (see `.env.example` `DATASET_SIZE_*`, `FRA_SIZE_GB=4`) — documented lab-scale limitation, state it plainly in the report.
- Health checks poll Oracle's actual listener/SQL readiness, not just "container running."

## When starting work each session

1. Read-only check: `docker ps` to confirm `oracle-free`'s current state before any operation that needs it running (most schema/RMAN work) or needs it stopped (bringing up `db-recovery`).
2. Before stopping `oracle-free` for a DR Lab session, tell the user it's happening (per ADR-0003 this no longer requires asking first every time, but transparency still matters) and restart it afterward.
