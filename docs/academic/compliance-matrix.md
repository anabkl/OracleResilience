# OracleResilience — Academic Compliance Matrix

**Purpose:** Line-by-line comparison of every mandatory requirement in the professor's own documents — `General Project Guidelines.pdf` and `Projects.pdf` (Project 02) — against the current state of this repository's deliverables. No requirement on this page is inferred, paraphrased from a skill file, or assumed; every row cites the exact source text and the exact current evidence (or gap).

Status date: 2026-12-20. Supersedes the acceptance verdict in `docs/runbooks/27-final-decision-updated-2026-12-20.md`, which was issued before this document-format compliance check was performed.

Legend: ✅ PASS · ⚠️ PARTIAL (exists, non-compliant in form or incomplete) · ❌ FAIL (missing) · 🔧 IN PROGRESS (this review round)

---

## 1. Deliverable 1 — Technical Report (`General Project Guidelines.pdf`, §6)

**Requirement (verbatim):** PDF, **25–40 pages excluding appendices**, "clear, academic, and professional English", with exactly these 16 sections: Cover Page; Abstract and Keywords; General Introduction; Client Company Presentation; Requirements Analysis and Project Specifications; Technology Assessment and Justification; System Design and Architecture; Implementation Environment; Solution Implementation; Practical Usage Examples; Testing and Validation; Performance and Reliability Evaluation; Challenges Encountered and Solutions; Discussion and Future Improvements; General Conclusion; References and Appendices.

| # | Section (exact title) | Current state | Status |
|---|---|---|---|
| — | Language | Current `rapport-oracleresilience.docx/.pdf` is **French**, 31 custom sections | ❌ FAIL |
| — | Page count | Current PDF ≈13 pages (reported by user) | ❌ FAIL |
| — | Structure | 31 sections, not mapped to the 16 required titles | ❌ FAIL |
| 1 | Cover Page | Exists (French) — needs institution/program/course/title/team/professor/year, English | ⚠️ PARTIAL |
| 2 | Abstract and Keywords | Exists as French intro paragraph, not a formal abstract+keywords block | ⚠️ PARTIAL |
| 3 | General Introduction | Exists (French) | ⚠️ PARTIAL |
| 4 | Client Company Presentation | Exists as "contexte métier" (insurance fiction) | ⚠️ PARTIAL |
| 5 | Requirements Analysis and Project Specifications | Exists, scattered across multiple French sections (cahier des charges, risques) | ⚠️ PARTIAL |
| 6 | Technology Assessment and Justification | Partially covered (tooling list) but not a justified comparison | ⚠️ PARTIAL |
| 7 | System Design and Architecture | Exists as ASCII-art diagram only — **no real rendered diagram image** | ⚠️ PARTIAL |
| 8 | Implementation Environment | Exists (`docs/architecture/environment.md` content referenced) | ✅ covered in source docs |
| 9 | Solution Implementation | Exists, scattered (RMAN strategy, scheduling, retention, secondary copy) | ⚠️ PARTIAL |
| 10 | Practical Usage Examples | Exists but mostly commands without surrounding explanation | ⚠️ PARTIAL |
| 11 | Testing and Validation | Exists (DR Lab, Cron validation) | ⚠️ PARTIAL (needs reconciliation, see §4) |
| 12 | Performance and Reliability Evaluation | RPO/RTO numbers exist but conflate several distinct measurements (see §4) | ⚠️ PARTIAL |
| 13 | Challenges Encountered and Solutions | Exists (Cron FDA root cause, exception-leak fix) | ✅ substantively present |
| 14 | Discussion and Future Improvements | Exists as "limites/perspectives" | ⚠️ PARTIAL |
| 15 | General Conclusion | Exists | ⚠️ PARTIAL |
| 16 | References and Appendices | Not present as a formal, cited bibliography | ❌ FAIL |
| — | Real diagrams with captions | **None** — only ASCII-art text blocks before this review round | ❌ FAIL → 🔧 fixed this round (5 real vector figures generated, see `docs/academic/diagrams/`) |
| — | Real screenshots | None captured this session (Playwright install previously hung) | ⚠️ PARTIAL — being re-attempted (task #86) |
| — | Long scripts as excerpts only, full scripts in Git | Honored already (report cites paths, doesn't paste full scripts) | ✅ PASS |

**Verdict for Deliverable 1 as it stands: NON-COMPLIANT** (wrong language, wrong structure, wrong length, no real diagrams). Full rebuild required — in progress, task #83.

---

## 2. Deliverable 2 — Defense Presentation (`General Project Guidelines.pdf`, §6)

**Requirement (verbatim):** PPTX or PDF, **12–15 slides**, covering these 12 topics: Company background and project context; Business problem and client requirements; Assigned mission and objectives; Proposed technical architecture; Selected technologies and justification; Main implementation stages; Implemented features and components; Practical usage examples; Testing and validation scenarios; Measurable results; Challenges encountered and solutions; Limitations, recommendations, and conclusion. "Must summarize the mission, not reproduce the full report."

| Check | Current state | Status |
|---|---|---|
| Slide count | 22 slides (French) | ❌ FAIL (7–10 slides over limit) |
| Language | French | ❌ FAIL |
| 12 topics covered | Content exists but spread across 22 slides with extra detail-slides not in the official list (e.g. separate slides for retention policy, security, reproducibility — these belong in the report, not a 12-topic summary deck) | ⚠️ PARTIAL |
| Speaker notes | Present (French) on all 22 slides | ✅ mechanism works, needs English rebuild |
| Format | PPTX | ✅ PASS |

**Verdict for Deliverable 2: NON-COMPLIANT** (slide count almost 1.5× the limit, wrong language). Full rebuild required — in progress, task #84.

---

## 3. Deliverables 3–5 and General Technical Requirements

| Item | Requirement source | Current state | Status |
|---|---|---|---|
| Deliverable 3 — Source code/scripts | Guidelines §6 | `rman/`, `scripts/`, `scheduler/`, `backend/`, `frontend/` — organized, version-controlled, documented in runbooks | ✅ PASS |
| Deliverable 4 — Repository (README, prereqs, install, diagrams, tests, evidence, report, slides, no secrets) | Guidelines §6 | README.md exists but **its own status section is stale** — still says "the written technical report and defense slides have not yet been started", contradicted by the (now non-compliant but existing) files in `docs/academic/`. No secrets found in a prior audit. Diagrams were text-only before this round. | ⚠️ PARTIAL — README needs an update pass (added to task #89/#90) |
| Deliverable 5 — Working technical demonstration | Guidelines §6 | No rehearsed demonstration script exists yet; individual capabilities are proven (runbooks) but not assembled into a single demo walkthrough | ❌ FAIL → 🔧 task #88 |
| §4.1 Architecture diagrams (technical/deployment/sequence/data flow as relevant) | Guidelines §4.1 | Only ASCII-art before this round | ⚠️ PARTIAL → 🔧 5 real figures generated this round (architecture, sequence, DR scenarios, RPO/RTO chart, security) |
| §4.3 Automation/code quality (structured, documented, version-controlled, reusable, no hardcoded secrets) | Guidelines §4.3 | Verified in multiple prior security audits (`docs/runbooks/09-security-audit.md`, `16-...`) | ✅ PASS |
| §4.4 Security/compliance (least privilege, account separation, no plaintext secrets, audit logging) | Guidelines §4.4 | Verified; one known gap: Python `pip-audit` not run (disk-pressure induced hang, honestly documented) | ⚠️ PARTIAL (documented limitation, not a fabrication) |
| §4.5 Measurable results defined before testing, with before/after comparisons, no unsupported "efficient/reliable/secure" claims | Guidelines §4.5 | RPO/RTO/retention/integrity measured with real evidence; some claims in the current French report use informal phrasing that needs tightening in the English rebuild | ⚠️ PARTIAL → addressed in task #83/#85 |
| §8 Academic integrity (AI use disclosed, team understands/can explain everything) | Guidelines §8 | Not yet an explicit statement in the report; AI assistance is a matter of record in this session's own transparency, not hidden | ⚠️ PARTIAL → add explicit AI-use statement in rebuilt report (References/Appendices or a short methodology note) |

---

## 4. Project 02 — Scenario-Specific Acceptance Criteria (`Projects.pdf`)

**Requirement (verbatim):** "Automated backups complete successfully; recovery tests prove usability; full, datafile, and point-in-time recovery scenarios are demonstrated; observed RPO/RTO are measured against defined targets."

| Criterion | Evidence | Status |
|---|---|---|
| Automated backups complete successfully | 3 confirmed real unattended Cron successes (`evidence/metrics/job_history.jsonl`: `level1_differential_20261220T140500Z`, `archivelog_20261220T141500Z`, `archivelog_20261220T143001Z`, all `triggered_by:"cron"`, `SUCCESS`) | ✅ PASS |
| Recovery tests prove usability | DR Lab Scenarios A/B/C executed with actual business-row verification (not just `RESTORE VALIDATE`) | ✅ PASS |
| Full, datafile, PITR scenarios demonstrated | Scenario A (full, 46s), B (datafile, 6s), C (PITR, 37s) — all real RMAN executions against `db-recovery` | ✅ PASS |
| Observed RPO/RTO measured against defined targets | RPO: live Cron-gap min 900.625s (~15.01 min) vs. 15-min target — PASS; single-marker transaction-protection latency 9.318s (**a different, non-interchangeable metric — see note below**); RTO: 46/6/37s core RMAN time vs. 60-min target — PASS (total service recovery time incl. container start documented separately in `docs/runbooks/08-rman-dr-final-validation.md`) | ✅ PASS, pending the accuracy pass in task #85 to make this distinction explicit everywhere it's cited |

**Technical-accuracy note carried into task #85 (PHASE 3):** the report and slides must never present the 9.318s *marker-to-protection latency* and the 900.625s *live Cron schedule gap* as the same number — they measure different things (one is "how fast is a single committed transaction captured by the next archivelog backup", the other is "how far apart are two consecutive real backups in the deployed schedule"). The 7209.31-minute `worst_case_rpo_minutes` figure in `evidence/metrics/rpo_measurement.json` must always be labeled as an artifact of the pre-fix Full-Disk-Access outage window, never as a live-schedule characteristic.

**Verdict for Project 02 scenario acceptance criteria: PASS** — the underlying engineering is sound and evidenced; what is non-compliant is the *documentation format*, not the system itself.

---

## 5. Summary

| Deliverable | Verdict |
|---|---|
| 1. Technical report | ❌ NON-COMPLIANT (language, structure, length, diagrams) — rebuild in progress |
| 2. Defense presentation | ❌ NON-COMPLIANT (slide count, language) — rebuild in progress |
| 3. Source code/scripts | ✅ COMPLIANT |
| 4. Repository | ⚠️ PARTIAL (stale README status section) |
| 5. Working demonstration | ❌ NOT YET ASSEMBLED — in progress |
| Project 02 engineering/acceptance criteria | ✅ COMPLIANT (real, evidenced) |

**Overall: the underlying engineering work satisfies Project 02's acceptance criteria. The academic documentation does not yet satisfy the Guidelines' mandatory deliverable formats and must be rebuilt before this project is ready for defense.** This matrix will be re-run against the rebuilt deliverables before the final compliance report (task #91).
