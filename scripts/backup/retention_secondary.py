#!/usr/bin/env python3
"""OracleResilience — safe retention cleanup for the secondary backup
copy. The secondary copy (scripts/backup/sync_secondary.py) only ever
adds pieces, never removes any — it's a trust boundary, not a mirror of
primary's lifecycle. Left unmanaged forever, it eventually exhausts host
disk, which is the real problem this script addresses.

**Design history, and why it changed (read before touching this file):**
An earlier version of this script treated "this piece's filename is
absent from `V$BACKUP_PIECE WHERE status='A'`" as proof of obsolescence.
An independent technical review correctly rejected that: catalog-row
absence is not the same claim as "RMAN's retention policy has decided
this is obsolete." Investigating a real discrepancy this caused (see
docs/runbooks/11-storage-dashboard-hardening.md and
docs/runbooks/12-uncataloged-pieces-investigation.md) found:
  - No evidence of controlfile circular-record aging (the BACKUP PIECE
    record section was at 64/1006 — nowhere near full — and
    CONTROL_FILE_RECORD_KEEP_TIME, at 7 days, had not even elapsed for
    the affected pieces).
  - A real CONTAINER_DATA visibility gap in the monitoring account
    explained most of the original "missing" pieces (31 of 40) — they
    were fully cataloged, just invisible to a PDB-scoped or
    improperly-scoped CDB$ROOT query. `CONTAINERS(V$BACKUP_PIECE)` is
    the correct, complete view (see scripts/backup/storage_inventory.py).
  - The remaining 9 pieces genuinely have zero catalog trace anywhere —
    but a from-scratch isolated restore in db-recovery, targeting a
    point in time only their generation covers, used several of them for
    real and produced a correct, fully consistent database (2001
    clients, 3000 policies, data timestamped through the expected
    point). They are real, intact, needed backups that RMAN's own
    bookkeeping has simply forgotten — not obsolete ones.

This script now asks RMAN itself, the only authoritative source: `REPORT
OBSOLETE` (rman/validation/report_obsolete.rman), which evaluates the
REAL, currently-configured recovery-window policy against RMAN's own
catalog. A piece this script ever proposes for deletion must be named in
that report's real output, captured fresh at run time — never inferred
from catalog-row absence, which this investigation showed can be present
for entirely different, unrelated reasons. A piece with zero catalog
trace is never a deletion candidate here, regardless of flags — see
scripts/backup/storage_inventory.py for surfacing those for manual
review instead.

Safety model (non-negotiable):
  - DEFAULT MODE IS DRY RUN. Deletion requires --delete AND
    --confirm-candidates <path>, where <path> must be a candidates file
    this same script wrote on an earlier dry run, and the candidate set
    in that file must still exactly match a *fresh* REPORT OBSOLETE
    re-run at delete time (not the stale file alone) — a mismatch
    (anything added or removed in between) aborts with no deletion. This
    is what "require explicit approval of the exact candidates" means in
    practice: approval of a stale list is refused.
  - Fails closed: any RMAN/job error, unexpected or incomplete output,
    or output missing the expected policy/banner markers aborts with
    zero candidates. Never falls back to inferring from catalog absence.
  - Acquires the shared pipeline lock (scripts/lib/common.sh) before
    running, so this never races a concurrent backup/sync/verify job.

Usage:
  scripts/backup/retention_secondary.sh
      # dry run: prints candidates, writes evidence/retention/candidates_<ts>.json
  scripts/backup/retention_secondary.sh --delete --confirm-candidates <path>
      # deletes only if <path>'s candidate set still matches fresh REPORT OBSOLETE output
"""
import json
import os
import re
import subprocess
import sys
import time

SECONDARY_PATH = os.environ["BACKUP_SECONDARY_PATH"]
MANIFEST_PATH = os.path.join(SECONDARY_PATH, "manifest.json")
# Computed relative to this file, not from an env var — common.sh's
# ORACLERESILIENCE_ROOT is a plain shell variable, never exported to
# Python subprocesses.
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CANDIDATES_DIR = os.path.join(REPO_ROOT, "evidence", "retention")

# Matches a "  Backup Piece   <key>   <date>   <path>" line from RMAN's own
# REPORT OBSOLETE text output. Anchored on the literal "Backup Piece"
# column label (stable across RMAN versions) — the absolute path is
# whatever follows after the key/date columns.
PIECE_LINE_RE = re.compile(r"^\s*Backup Piece\s+\d+\s+\S[\S ]*?\s(/\S+)\s*$")


def run_report_obsolete() -> str:
    """Runs RMAN's REPORT OBSOLETE against the real, currently-configured
    retention policy and returns its raw stdout+stderr. Raises on any
    non-zero exit — callers must treat that as "no candidates", never
    attempt to parse partial output."""
    result = subprocess.run(
        [os.path.join(REPO_ROOT, "scripts/backup/run_rman.sh"),
         "rman/validation/report_obsolete.rman"],
        cwd=REPO_ROOT, capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"run_rman.sh exited {result.returncode} — refusing to propose any "
            f"retention candidates. stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return result.stdout + "\n" + result.stderr


def parse_obsolete_pieces(output: str) -> set[str]:
    """Extracts backup-piece basenames from REPORT OBSOLETE's real text
    output. Fails closed: raises if the output doesn't contain one of the
    two expected, mutually-exclusive outcomes RMAN actually prints —
    never guesses from a shape it doesn't recognize."""
    if "RMAN-" in output and "no obsolete backups found" not in output:
        # Any RMAN error code anywhere in the output is a hard failure,
        # even if a plausible-looking report also printed — partial or
        # ambiguous output must never be trusted for a decision this
        # consequential.
        for line in output.splitlines():
            if "RMAN-" in line:
                raise RuntimeError(f"REPORT OBSOLETE output contains an RMAN error: {line.strip()}")

    if "no obsolete backups found" in output:
        return set()

    if "Report of obsolete backups and copies" not in output:
        raise RuntimeError(
            "REPORT OBSOLETE output matched neither 'no obsolete backups found' "
            "nor the expected report header — refusing to guess. Raw output:\n" + output
        )

    pieces = set()
    for line in output.splitlines():
        m = PIECE_LINE_RE.match(line)
        if m:
            pieces.add(os.path.basename(m.group(1)))
    return pieces


def main() -> int:
    args = sys.argv[1:]
    do_delete = "--delete" in args
    confirm_path = None
    if "--confirm-candidates" in args:
        idx = args.index("--confirm-candidates")
        if idx + 1 >= len(args):
            print("[retention] --confirm-candidates requires a path argument.", file=sys.stderr)
            return 2
        confirm_path = args[idx + 1]

    if do_delete and not confirm_path:
        print("[retention] --delete requires --confirm-candidates <path> naming the exact "
              "candidates file you reviewed. Refusing to proceed without it.", file=sys.stderr)
        return 2

    if not os.path.exists(MANIFEST_PATH):
        print(f"[retention] no manifest at {MANIFEST_PATH} — nothing to do.")
        return 0

    with open(MANIFEST_PATH) as f:
        manifest: dict = json.load(f)

    try:
        obsolete_output = run_report_obsolete()
        obsolete_pieces = parse_obsolete_pieces(obsolete_output)
    except RuntimeError as e:
        print(f"[retention] FAILING CLOSED — {e}", file=sys.stderr)
        print("[retention] zero candidates proposed. Nothing is deleted.", file=sys.stderr)
        return 1

    candidates = sorted(name for name in manifest if name in obsolete_pieces)

    if not candidates:
        print("[retention] RMAN's REPORT OBSOLETE (real, currently-configured recovery-window "
              "policy) names zero backup pieces as obsolete. Nothing is a retention candidate.")
    else:
        total_bytes = sum(manifest[n].get("size_bytes", 0) for n in candidates)
        print(f"[retention] RMAN REPORT OBSOLETE names {len(candidates)} piece(s) also present "
              f"in the secondary manifest — {total_bytes / 1024 / 1024:.1f} MB total:")
        for name in candidates:
            entry = manifest[name]
            print(f"  {name}  ({entry.get('size_bytes', 0) / 1024 / 1024:.1f} MB, "
                  f"synced {entry.get('synced_at', 'unknown')})")

    os.makedirs(CANDIDATES_DIR, exist_ok=True)
    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    candidates_file = os.path.join(CANDIDATES_DIR, f"candidates_{ts}.json")
    record = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": "RMAN REPORT OBSOLETE (rman/validation/report_obsolete.rman)",
        "candidates": candidates,
    }
    with open(candidates_file, "w") as f:
        json.dump(record, f, indent=2)
    print(f"\n[retention] Candidate list written to {candidates_file}.")

    if not do_delete:
        if candidates:
            print(f"[retention] DRY RUN — nothing deleted. Review {candidates_file}, then re-run "
                  f"with:\n  scripts/backup/retention_secondary.sh --delete "
                  f"--confirm-candidates {candidates_file}")
        return 0

    with open(confirm_path) as f:
        confirmed = json.load(f)
    confirmed_set = set(confirmed.get("candidates", []))
    fresh_set = set(candidates)
    if confirmed_set != fresh_set:
        print(f"[retention] REFUSING TO DELETE: the candidate set in {confirm_path} no longer "
              f"matches a fresh REPORT OBSOLETE re-check.\n"
              f"  in confirmed file only: {sorted(confirmed_set - fresh_set)}\n"
              f"  newly obsolete, not yet reviewed: {sorted(fresh_set - confirmed_set)}\n"
              f"Re-run without --delete to get a current candidates file, review it, then retry.",
              file=sys.stderr)
        return 1

    if not fresh_set:
        print("[retention] Confirmed candidate set is empty — nothing to delete.")
        return 0

    removed = 0
    freed_bytes = 0
    for name in sorted(fresh_set):
        entry = manifest[name]
        path = os.path.join(SECONDARY_PATH, name)
        try:
            if os.path.exists(path):
                os.remove(path)
            del manifest[name]
            removed += 1
            freed_bytes += entry.get("size_bytes", 0)
        except OSError as e:
            print(f"[retention] failed to remove {name}: {e}", file=sys.stderr)

    tmp_path = MANIFEST_PATH + ".tmp"
    with open(tmp_path, "w") as f:
        json.dump(manifest, f, indent=2, sort_keys=True)
    os.replace(tmp_path, MANIFEST_PATH)

    print(f"\n[retention] removed {removed} piece(s), freed {freed_bytes / 1024 / 1024:.1f} MB, "
          f"all confirmed present in a fresh REPORT OBSOLETE re-check immediately before deletion.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
