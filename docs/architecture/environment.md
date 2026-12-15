# Environment Assessment

Audited 2026-12-12, non-destructively, via `uname`, `sw_vers`, `sysctl`, `df`, `docker info/ps/images/volumes/network`, `docker stats`, and version checks. No destructive command was run.

## Hardware

- **Model/CPU**: Apple Silicon, arm64, 8 physical/logical CPUs reported to Docker (`Darwin ... RELEASE_ARM64_T8103` → M1).
- **RAM**: 8 GB total host memory.
- **Disk**: 228 GiB total, **only ~20 GiB free** (39% actually used but inode/space layout leaves little headroom) at audit time.
- **Swap**: 13.3 GB configured, **12.8 GB already in use** — the host is already under real memory pressure independent of this project.

## OS / Software

- macOS 26.2.1 (build 26B131).
- Docker Desktop 29.1.3, Compose v2.40.3-desktop.1, Buildx v0.29.1.
- **Docker Desktop VM memory limit: 3.827 GiB** — this, not the 8 GB host figure, is the real ceiling for anything run in containers.
- Python 3.14.7 (`/opt/homebrew/bin/python3`), Node v22.18.0, npm 10.9.3, Git 2.54.0.
- No `sqlplus`/`sql`/`rman` on the host — expected; these run inside the Oracle container only.

## Existing Docker state (do not touch)

- Running: `oracle-free` (gvenzl/oracle-free:latest, port **1521**, env `ORACLE_SID=FREE`, **no bind-mounted volume** — its data lives in the container's writable layer only). This is the user's existing university-lab database. Its SYS/SYSTEM password is deliberately never recorded in this repo (CLAUDE.md rule 7) — an earlier version of this line did record it in plaintext; redacted 2026-12-15 during the security audit (docs/runbooks/09-security-audit.md). That value was already pushed to the public GitHub remote in prior commits and should be treated as exposed — see the audit doc for the recommended response.
- Also running: several Supabase project stacks and a "neuralforex" stack unrelated to this project, consuming additional Docker VM memory.
- `docker stats` at audit time: `oracle-free` alone = **2.38 GiB** of the 3.83 GiB Docker VM limit; combined with other running containers, headroom was **under 1 GiB**.
- Decision taken with the user (see ADR-0001): **OracleResilience will not run its Oracle container at the same time as `oracle-free`.** The user stops `oracle-free` manually before an OracleResilience session and restarts it afterward for their coursework. Claude Code will never stop/start `oracle-free` without asking first, each time.
- As a safety margin against this being forgotten, OracleResilience's primary DB container binds host port **1522** (not 1521), so an accidental double-start fails loudly on the app layer even if it doesn't collide on Oracle's own listener internals.

## Images already present that are reusable

- `gvenzl/oracle-free:latest` is already pulled (3.33 GB on disk, shared layers) — OracleResilience can reuse this exact image without a second multi-GB download, pinned by digest once selected (see ADR-0002).

## Constraints this drives into the design

1. **Memory**: only one Oracle instance (primary OR recovery) can run at a time in practice. The recovery environment is explicitly on-demand (`docker compose --profile recovery up`), never part of the default `up`.
2. **Disk**: ~20 GB free total must cover the Oracle image (already cached, free), primary datafiles/FRA, archived logs, synthetic insurance data, primary backups, "secondary" backup copy, and evidence/logs. This requires small, configurable dataset sizes (default: small, e.g. a few thousand policies/claims — see `database/`), tight FRA sizing, and short backup retention windows tuned for a lab, not production scale. This will be explicitly documented as a lab-scale limitation in the final report (General Guidelines require honest limitation disclosure, §14 of the report structure).
3. **"Separate backup copy" on a single-disk laptop**: there is no second physical disk or remote endpoint available in this environment. The secondary backup copy is implemented as a **local laboratory simulation** (a second Docker volume on the same physical disk, optionally exposed by a lightweight local object-store/second mount), and the report will explicitly state this does **not** provide real site-level disaster protection — satisfying the "never claim two volumes on one disk = full DR" rule in the brief.
4. **CPU**: 8 cores available is generous; CPU is not expected to be a bottleneck for a lab-scale Oracle Free instance plus FastAPI/Next.js.

## Open items for the user

- Docker Desktop's memory ceiling (3.83 GiB) is independent of this project; if increasing it later becomes useful (e.g. to run primary + recovery containers simultaneously for a scenario demo), that's a Docker Desktop preference change the user would need to make manually — flagged here, not assumed.
