#!/usr/bin/env python3
"""OracleResilience — integrity audit of the separate backup copy.

sync_secondary.py verifies each piece once, when it is copied. Storage can
still go bad later (bit rot, a faulty disk, ransomware, a human mistake).
This audit re-reads EVERY piece listed in backups/secondary/manifest.json,
recomputes its SHA-256 and compares it with the hash recorded at copy time.

Exit 0 = every piece intact. Exit 1 = at least one piece missing or altered
(the caller, verify_secondary.sh, then raises a FAILED alert).

Writes a JSON report to evidence/metrics/secondary_audit_<timestamp>.json.
"""
import hashlib
import json
import os
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SECONDARY = os.path.join(ROOT, os.environ.get("BACKUP_SECONDARY_PATH", "./backups/secondary"))
MANIFEST = os.path.join(SECONDARY, "manifest.json")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    manifest = json.load(open(MANIFEST))
    t0 = time.time()
    bad, ok, total_bytes = [], 0, 0
    for name, entry in sorted(manifest.items()):
        path = os.path.join(SECONDARY, name)
        if not os.path.exists(path):
            bad.append({"piece": name, "problem": "missing"})
            continue
        digest = sha256(path)
        total_bytes += os.path.getsize(path)
        if digest != entry["sha256"]:
            bad.append({"piece": name, "problem": "checksum mismatch",
                        "expected": entry["sha256"][:16], "found": digest[:16]})
        else:
            ok += 1
    report = {"audited_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "pieces": len(manifest), "intact": ok, "problems": bad,
              "bytes_hashed": total_bytes, "seconds": round(time.time() - t0, 2)}
    out = os.path.join(ROOT, "evidence", "metrics", f"secondary_audit_{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(report, open(out, "w"), indent=2)
    print(f"[audit] {ok}/{len(manifest)} pieces intact, {len(bad)} problem(s), "
          f"{total_bytes/1e6:.0f} MB hashed in {report['seconds']}s -> {os.path.relpath(out, ROOT)}")
    for b in bad:
        print(f"[audit] PROBLEM {b['piece']}: {b['problem']}", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
