# ADR-0001: OracleResilience does not run concurrently with the existing `oracle-free` lab container

- **Status**: Accepted (superseded — see note below)
- **Date**: 2026-12-12

> **Superseded by ADR-0003** (2026-12-12): the user's coursework finished, and they explicitly directed this project to reuse `oracle-free` directly as its own database rather than running a separate `db-primary`. The "never touch `oracle-free` without asking every time" posture below no longer applies to this project's own non-destructive stop/restart of it (ADR-0003 §8) — `oracle-free` is now this project's database, not an unrelated thing to avoid. The memory-ceiling concurrency problem this ADR solved is also moot: there is no second always-on Oracle instance anymore, only the on-demand `db-recovery` container. Kept as the historical record of the original reasoning; do not edit the body below.

## Context

The development Mac has only 8 GB RAM, and Docker Desktop's VM is capped at 3.83 GiB. An audit (`docker stats`) showed the user's existing `oracle-free` container (used for separate university coursework, unrelated to this project) already consuming 2.38 GiB of that 3.83 GiB ceiling, with host swap at 12.8/13.3 GB used. A second full Oracle Database Free instance for OracleResilience needs roughly 2+ GiB itself, which does not fit alongside `oracle-free` without reconfiguration.

Three options were presented to the user:
1. Raise the Docker Desktop memory limit.
2. Run OracleResilience with `oracle-free` manually stopped during sessions.
3. Share a single Oracle instance via a second PDB/schema instead of a second container.

## Decision

The user chose option 2. `oracle-free` is stopped manually by the user before an OracleResilience session and restarted afterward for their lab work. Claude Code must never stop or start `oracle-free`, or touch its volumes, without asking the user first — every time, not just once (per the session's standing safety rules on destructive/shared-state actions).

OracleResilience's primary database container is bound to host port **1522** (not 1521) as a defense-in-depth measure, so that if `oracle-free` is accidentally left running, port allocation fails fast and visibly rather than silently contending for Oracle's listener.

## Consequences

- OracleResilience keeps its own dedicated Docker Compose stack and named volumes, as required by the project brief — no compromise on "dedicated environment."
- The user bears a small manual step (stop/start) per session; this is acceptable given it preserves both environments' independence and avoids any risk of cross-project interference.
- The recovery-environment container (used only for the Disaster Recovery Lab scenarios) is further gated behind a Compose profile so it is never started by default, minimizing the chance of a three-way memory conflict (oracle-free + OracleResilience primary + OracleResilience recovery).
- If a live demo ever needs the recovery container running at the same time as the primary (e.g. side-by-side comparison), the user will need to raise the Docker Desktop memory limit for that session — documented as a known limitation, not silently worked around.
