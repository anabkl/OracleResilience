---
name: academic-defense-prep
description: Prepare the technical report, defense presentation, and live-demo rehearsal for OracleResilience's Master's project defense (15-minute format, both team members must be able to answer questions). Use when writing the report, building slides, or rehearsing the demo/Q&A.
---

# Academic Documentation & Defense Preparation

## Mandatory deliverable shapes (do not improvise structure)

1. **Technical report**: 25–40 pages excluding appendices, professional/academic English, the exact 16 sections from `General Project Guidelines.pdf` §6 Deliverable 1 (Cover Page; Abstract/Keywords; General Introduction; Client Company Presentation; Requirements Analysis; Technology Assessment & Justification; System Design & Architecture; Implementation Environment; Solution Implementation; Practical Usage Examples; Testing and Validation; Performance and Reliability Evaluation; Challenges Encountered and Solutions; Discussion and Future Improvements; General Conclusion; References and Appendices). Long scripts live in the Git repo; the report includes only relevant excerpts, always explained, never bare screenshot dumps.
2. **Defense presentation**: 12–15 slides (PPTX or PDF), the 12 topics from Guidelines §6 Deliverable 2, summarizing the mission — not reproducing the full report.
3. **Source code/scripts**: organized, with clear execution instructions (this is what `README.md` and `docs/runbooks/` are for).
4. **GitHub/GitLab repo**: README, prerequisites, install steps, diagrams, test scenarios, evidence, report PDF, presentation — no secrets. Only publish with the user's explicit approval.
5. **Live demonstration**: must cover main functionality, automated script execution, ≥1 realistic business scenario, behavior under an actual error/incident, and the measured results — consistent with what the report claims (never stage a demo that diverges from documented reality).

## 15-minute defense structure (rehearse to time)

- 3 min: context, solution, architecture.
- 5 min: live technical demonstration.
- 2 min: tests and results.
- 5 min: committee questions + individual assessment — **both team members must be able to answer**, including on scripts/choices the other person wrote.

## Preparing for Q&A

For each major milestone, before moving on, write down (in `docs/decisions/` or a running notes file):
- Why this architectural/technology choice over the alternatives considered.
- What would happen if a specific assumption were wrong (e.g. "what if the secondary copy were also lost?" — answer honestly: it's a same-disk simulation, state the real limitation).
- What's the actual measured number, and how was it obtained (point to the evidence file).
- What's NOT done / what's a known limitation (the brief explicitly rewards honest limitation disclosure over overclaiming).

## Non-negotiables

- Never invent team-member names or contributions not actually provided by the user.
- Never let the report/slides claim something evidence doesn't back — every "our solution is reliable/secure/efficient" style claim needs a citation to a specific test/log/metric.
- Keep `docs/requirements/traceability-matrix.md` as the backbone of the "Testing and Validation" and "Performance and Reliability" report sections — map claims to IDs.
