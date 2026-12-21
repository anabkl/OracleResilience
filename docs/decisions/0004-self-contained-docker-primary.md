# ADR-0004: Self-contained Docker environment (own `db-primary`), destructive drills B and C on the primary

- **Status**: Accepted (supersedes ADR-0003)
- **Date**: 2026-12-18
- **Deciders**: Khalid Morjan (with the MVP context from Anas Lahraoui)

## Context

ADR-0003 made the project reuse a pre-existing, hand-configured container
(`oracle-free`) on one team member's laptop. That worked for the MVP but had
three consequences that conflict with the assignment:

1. **Not reproducible.** The professor requires the project to run on Docker,
   and Guidelines §6 (Deliverable 4) require that "an external reviewer can
   reproduce the solution". With ADR-0003 nobody else could: the primary
   database was not described by any file in the repository.
2. **Destructive tests could not touch the primary**, because it also held
   unrelated coursework. All three DR scenarios therefore ran on the recovery
   sandbox, which is less realistic for datafile loss and human error (those
   incidents happen on the production database and are repaired *in place*).
3. **The image tag floated.** A newer `gvenzl/oracle-free` build (23.26.4)
   raises `RMAN-00600 [8534]` on `DELETE NOPROMPT EXPIRED BACKUP` (reproduced
   2026-12-18; the 23.26.3 build used by the MVP does not).

## Decision

1. `docker-compose.yml` defines **`db-primary`** with three named volumes that
   mirror real storage tiers: `primary_oradata` (datafiles, redo, control
   files), `primary_fra` (Fast Recovery Area) and `primary_backups` (primary
   backup storage). The **separate copy** stays a host folder
   (`backups/secondary`), and `db-recovery` mounts it read-only.
2. **One command** (`scripts/bootstrap.sh`) builds everything from nothing:
   random secrets in `.env` (0600), ARCHIVELOG + FRA, least-privilege accounts,
   schema, synthetic data, RMAN configuration, first Level 0 backup. Every step
   is idempotent. Measured: 64 s on the reference machine.
3. The Oracle image is **pinned by digest** to the 23.26.3 build
   (`sha256:7ed34d0a…`), the build the MVP evidence was produced on and on
   which `DELETE EXPIRED BACKUP` works.
4. **Drill placement follows the real incident:**
   - B (datafile loss) and C (human error) run **on the primary**, repaired in
     place, because that is where they happen and where the business feels
     them; the primary is a disposable lab database again.
   - A (site disaster) runs on **db-recovery, from the separate copy only**,
     because by definition the primary site is gone.
5. **No Docker socket and no secret in Compose.** Passwords come from `.env`;
   RMAN and SQL*Plus receive credentials on stdin, never on the command line.

## Consequences

- Any reviewer with Docker can reproduce the project in about two commands.
- The memory budget is two Oracle instances of up to 3 GB each, which fits an
  8 GB WSL2 VM; `db-recovery` still only runs on demand.
- ADR-0003's coexistence constraints (coursework schemas, never stopping
  `oracle-free`) no longer apply.
- Scenario C uses **PDB point-in-time recovery** (`RECOVER PLUGGABLE DATABASE
  ... UNTIL SCN`) instead of rewinding the whole CDB, so other PDBs and the root
  stay open. This exposed a real constraint (see runbook 07): after a PDB
  `OPEN RESETLOGS`, a later CDB-wide recovery from backups taken *before* it
  stops at the PITR SCN (`ORA-01196`). The drill now takes a new Level 0
  immediately after PITR, as Oracle recommends.
