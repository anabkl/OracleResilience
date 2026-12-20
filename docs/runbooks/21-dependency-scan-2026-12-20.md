# Dependency vulnerability scan — 2026-12-20

## Frontend — done, real result

```
cd frontend && npm audit
found 0 vulnerabilities
```

`npm audit --json` confirms `{"info":0,"low":0,"moderate":0,"high":0,"critical":0,"total":0}`
across all declared and transitive dependencies.

## Python (backend + root venvs) — NOT TESTED, environment-blocked

`pip-audit` is not installed in either venv and no other scanner
(`safety`, etc.) is available on this machine. Installing it was
attempted (`pip install pip-audit`) and hung for 8+ minutes without
completing or producing output — most likely tied to this machine's
disk being critically low during this session (down to 1.5 GB free,
see `docs/operations/disk-space-urgent-finding-2026-12-20.md`), though
the exact cause (disk I/O pressure vs. a slow network resolve) wasn't
isolated further. It was stopped cleanly rather than left running
against an already-strained disk.

For reference, the actually-installed, pinned versions in the backend
venv are current, recent major releases (not stale/ancient):
`oracledb==26.2.0`, `cryptography==51.0.1`, `cffi==2.1.1`. This is not a
substitute for a real scan and is not reported as one — it's only
context for how much risk this gap plausibly carries.

**Status: NOT TESTED.** Re-run `pip install pip-audit && pip-audit` in
both `.venv/` and `backend/.venv/` once more disk headroom is available.
