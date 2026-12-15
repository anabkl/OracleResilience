#!/usr/bin/env python3
"""OracleResilience — independent re-verification of the secondary backup
copy already on disk, against the SHA-256 recorded in its manifest at
sync time.

sync_secondary.py only ever hashes a piece once, at copy time, and trusts
the manifest forever after (see its own `already_synced` check, which
skips anything the manifest already marks verified) — reasonable for
performance on every backup job, but it means local corruption or bit rot
of an already-synced file would go undetected indefinitely. This script
is the independent check that should actually catch that: it re-reads
every file physically present in the secondary directory and recomputes
its hash, comparing against the manifest, not against oracle-free (which
may not even be running — this check needs no container, by design, so
it can also run when verifying what survived a real failure).

Usage: scripts/backup/verify_secondary.py
Exit codes: 0 = every manifest entry matches a correct, present file.
            1 = at least one mismatch, missing file, or untracked file.
"""
import hashlib
import json
import os
import sys

SECONDARY_PATH = os.environ["BACKUP_SECONDARY_PATH"]
MANIFEST_PATH = os.path.join(SECONDARY_PATH, "manifest.json")
CHUNK_SIZE = 4 * 1024 * 1024


def local_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK_SIZE), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    if not os.path.exists(MANIFEST_PATH):
        print(f"[verify] no manifest at {MANIFEST_PATH} — nothing synced yet.")
        return 1

    with open(MANIFEST_PATH) as f:
        manifest: dict = json.load(f)

    on_disk = {
        f for f in os.listdir(SECONDARY_PATH)
        if f != "manifest.json" and os.path.isfile(os.path.join(SECONDARY_PATH, f))
    }

    mismatches: list[str] = []
    missing: list[str] = []
    ok = 0

    for name, entry in sorted(manifest.items()):
        path = os.path.join(SECONDARY_PATH, name)
        if not os.path.exists(path):
            missing.append(name)
            print(f"[verify] {name}: MISSING (in manifest, not on disk)", file=sys.stderr)
            continue
        actual = local_sha256(path)
        expected = entry.get("sha256")
        if actual != expected:
            mismatches.append(name)
            print(f"[verify] {name}: CHECKSUM MISMATCH "
                  f"(manifest {expected[:12]}... != on-disk {actual[:12]}...)", file=sys.stderr)
        else:
            ok += 1

    untracked = on_disk - set(manifest.keys())
    for name in sorted(untracked):
        print(f"[verify] {name}: present on disk but not in manifest (untracked)", file=sys.stderr)

    print(f"[verify] {ok} verified, {len(mismatches)} mismatch(es), "
          f"{len(missing)} missing, {len(untracked)} untracked.")

    return 1 if (mismatches or missing or untracked) else 0


if __name__ == "__main__":
    sys.exit(main())
