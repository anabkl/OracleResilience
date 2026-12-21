# Team and distribution of responsibilities (Guidelines §3)

| Area | Anas Lahraoui | Khalid Morjan |
|---|---|---|
| Requirements analysis, traceability matrix | Lead (first version) | Review, final update |
| Architecture and technology choices | MVP architecture, ADR-0001 to 0003 | Self-contained Docker architecture, ADR-0004, diagrams |
| Database: schema, tablespaces, accounts | Lead | Hardening (credentials on stdin), security tests |
| RMAN configuration and backup scripts | Lead | Fixes, validation, image pinning |
| Automation: pipeline, cron, notifications | Pipeline, retry, sync, history | Cron installer, alert receiver, integrity audit, job context |
| Recovery scenarios | Manual first execution (A, B, C on the sandbox) | Automated DR Lab, in-place B and C, PDB PITR, RPO ledger |
| Tests and measurements | Manual measurements | 15-test suite, KPI builder, charts |
| Dashboard (FastAPI + Next.js) | Lead | Data feed from the new DR Lab results |
| Report, presentation, demo video, defense | | Lead |

Anas could not attend the defense; Khalid presents and answers for the whole project.

## Timeline

| Date | Milestone |
|---|---|
| 12 Dec 2026 | Analysis, design, schema, RMAN engine, backup automation, first manual DR run (MVP) |
| 15 Dec 2026 | Dashboard (FastAPI + Next.js) |
| 18 Dec 2026 | Self-contained Docker environment, automated DR Lab with measured MTTD/RTO/RPO, test suite, alerts, KPIs, diagrams |
| 19–20 Dec 2026 | Evidence run on the defense laptop, technical report, presentation, demo video |
| 21 Dec 2026 | Defense |
