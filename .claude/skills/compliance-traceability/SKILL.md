---
name: compliance-traceability
description: Verify OracleResilience work against the professor's mandatory requirements (General Project Guidelines.pdf and Projects.pdf, Project 02) and keep the requirements traceability matrix current. Use before marking any milestone complete, before writing report sections, and whenever asked "are we compliant" or "what's missing".
---

# Compliance & Requirements Traceability

OracleResilience is graded against two source documents, not against generic best practice: `General Project Guidelines.pdf` and `Projects.pdf` (Project 02 specifically — do not pull requirements from any of the other 21 projects in that file). The authoritative extraction lives in `docs/requirements/traceability-matrix.md`.

## When to use this skill

- Before marking any `docs/roadmap.md` item or `TaskUpdate` as completed.
- Before writing any section of the final technical report or defense slides.
- Whenever the user asks "are we compliant", "what's left", or "what does the professor actually require here".
- After implementing a feature, to confirm which traceability-matrix ID(s) it satisfies.

## How to use it

1. Open `docs/requirements/traceability-matrix.md`. Find the relevant ID(s) (`BIZ-*`, `TS-*`, `IMPL-*`, `AC-*`, `DLV-*`, `GEN-*`, `ENV-*`).
2. Check the row's **Status** column honestly:
   - *Not Started* → nothing built yet.
   - *In Progress* → partially built, not demonstrable end-to-end.
   - *Implemented* → built and runs, but not yet independently verified with evidence.
   - *Verified* → actually executed, with evidence saved under `evidence/` (logs, metrics, screenshots) that an external reviewer could check.
3. Never upgrade a row to *Verified* without a concrete evidence path to point to. If asked "is X done", answer with the row's real status, not an optimistic guess.
4. When new work lands, update the row's status directly in the matrix — do not let it drift from reality. This file is what both team members and the evaluation committee will use to check coverage.
5. Cross-check acceptance criteria (`AC-1`..`AC-4`) specifically before any claim like "recovery works" — these map directly to what the professor will test in the live demo and Q&A.

## Common failure modes to catch

- Treating `RESTORE VALIDATE` output as proof of `AC-2`/`AC-3` — it proves backups are structurally readable, not that recovery actually works. Only an executed restore+recover+open+verify cycle counts.
- Reporting a dashboard metric that was never driven by a real test (violates GEN-8, GEN-13).
- Drifting into scope from a different project in `Projects.pdf` (e.g. adding Prometheus/Grafana monitoring platform work belongs to Project 03, not here, unless it's a minimal supporting read of `V$` views already required by Project 02's own architecture).
- Forgetting to update the matrix after a milestone — it must reflect current reality at all times, since it will be cited in the final report's requirements-traceability discussion.
