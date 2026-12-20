#!/usr/bin/env python3
"""OracleResilience — syncs new RMAN backup pieces out of oracle-free's
writable layer (the "primary backup storage", which has no bind mount) to
a real, independent location on the host filesystem (the "separate backup
copy" required by the mandated architecture), verifying each copy with a
SHA-256 checksum computed independently on both sides.

This is the independent integrity gate identified as missing from every
benchmarked reference repo (docs/benchmark/comparison-matrix.md): a
mismatch here is caught and reported *before* anything is trusted for
recovery, not discovered only when a restore later fails.

Invoked by scripts/backup/sync_secondary.sh, which has already sourced
.env, acquired a lock, and confirmed the container is running. Reads
configuration from the environment (inherited from the calling shell),
not from argv, to stay consistent with the rest of this project's scripts.
"""
import hashlib
import json
import os
import subprocess
import sys
import time

CONTAINER = os.environ.get("ORACLE_CONTAINER_NAME", "oracle-free")
PRIMARY_PATH = os.environ["BACKUP_PRIMARY_PATH"]
SECONDARY_PATH = os.environ["BACKUP_SECONDARY_PATH"]
MANIFEST_PATH = os.path.join(SECONDARY_PATH, "manifest.json")

# Oracle's own controlfile-autobackup mechanism writes to the FRA's
# default location whenever a session runs without the persisted
# `CONFIGURE CONTROLFILE AUTOBACKUP FORMAT ... TO <PRIMARY_PATH>/...`
# in effect — confirmed for real: a single autobackup from 2026-12-12
# 17:41 (before that CONFIGURE was first issued) sat here, fully
# cataloged, genuinely needed, and silently never synced to secondary
# because this script only ever scanned PRIMARY_PATH. Scanning this
# directory too, every run, means that gap can't recur even if a future
# session ever runs without the configured format for any reason. See
# docs/runbooks/12-uncataloged-pieces-investigation.md.
FRA_AUTOBACKUP_PATH = os.environ.get(
    "ORACLE_FRA_AUTOBACKUP_PATH", "/opt/oracle/fast_recovery_area/FREE/autobackup"
)

CHUNK_SIZE = 4 * 1024 * 1024


def docker_exec(*args: str) -> str:
    result = subprocess.run(
        ["docker", "exec", CONTAINER, *args],
        capture_output=True, text=True, check=True,
    )
    return result.stdout


def list_remote_pieces() -> dict[str, str]:
    """Returns {basename: absolute remote path}, merging PRIMARY_PATH
    (the normal, expected location) with the FRA autobackup tree (a
    fallback location Oracle can write to directly — see
    FRA_AUTOBACKUP_PATH's own comment). PRIMARY_PATH wins on a name
    collision, since it's the path this project's own RMAN configuration
    deliberately targets."""
    pieces: dict[str, str] = {}
    out = docker_exec("bash", "-c", f"find {FRA_AUTOBACKUP_PATH} -type f 2>/dev/null || true")
    for line in out.splitlines():
        path = line.strip()
        if path:
            pieces[os.path.basename(path)] = path
    out = docker_exec("bash", "-c", f"ls -1 {PRIMARY_PATH} 2>/dev/null || true")
    for line in out.splitlines():
        name = line.strip()
        if name:
            pieces[name] = f"{PRIMARY_PATH}/{name}"
    return pieces


def remote_sha256(remote_path: str) -> str:
    out = docker_exec("sha256sum", remote_path)
    return out.split()[0]


def local_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK_SIZE), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest() -> dict:
    if os.path.exists(MANIFEST_PATH):
        with open(MANIFEST_PATH) as f:
            return json.load(f)
    return {}


def save_manifest(manifest: dict) -> None:
    tmp_path = MANIFEST_PATH + ".tmp"
    with open(tmp_path, "w") as f:
        json.dump(manifest, f, indent=2, sort_keys=True)
    os.replace(tmp_path, MANIFEST_PATH)


def main() -> int:
    os.makedirs(SECONDARY_PATH, exist_ok=True)
    manifest = load_manifest()

    remote_files = list_remote_pieces()
    already_synced = {
        name for name, entry in manifest.items()
        if entry.get("verified") and os.path.exists(os.path.join(SECONDARY_PATH, name))
    }
    to_sync = [f for f in remote_files if f not in already_synced]

    print(f"[sync] {len(remote_files)} piece(s) on primary (incl. FRA autobackup fallback), "
          f"{len(already_synced)} already synced+verified, "
          f"{len(to_sync)} to copy.")

    synced_ok = 0
    failed = []
    for name in to_sync:
        remote_path = remote_files[name]
        local_path = os.path.join(SECONDARY_PATH, name)
        print(f"[sync] copying {name} (from {remote_path})...")
        subprocess.run(
            ["docker", "cp", f"{CONTAINER}:{remote_path}", local_path],
            check=True,
        )
        remote_hash = remote_sha256(remote_path)
        local_hash = local_sha256(local_path)
        verified = remote_hash == local_hash
        manifest[name] = {
            "sha256": local_hash,
            "size_bytes": os.path.getsize(local_path),
            "synced_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "verified": verified,
        }
        if verified:
            synced_ok += 1
            print(f"[sync] {name}: OK (sha256 {local_hash[:12]}...)")
        else:
            failed.append(name)
            print(f"[sync] {name}: CHECKSUM MISMATCH "
                  f"(remote {remote_hash[:12]}... != local {local_hash[:12]}...)",
                  file=sys.stderr)

    save_manifest(manifest)

    print(f"[sync] done: {synced_ok} copied+verified, {len(failed)} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
