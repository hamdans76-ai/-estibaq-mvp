# Estibaq AI Core V2

Baseline: 9622bfd441c3d3b977aaed3c926d2173f926a50a

Status: development only; no production release.

## Modules
- NLP: reuse hybrid.py and train_local.py; evaluate independent Saudi dialect samples.
- Knowledge: synthetic tenant-scoped retrieval, citations, deny by default; later evaluate BGE-M3 and pgvector.
- Risk: reuse qeu_monitoring.py; verify coverage and exposure denominators.
- Quality: reuse service_quality.py; preserve missing-data behavior.
- Agents: proposed actions only until authorized human approval.
- Learning: reviewed labels, isolated holdout, version comparison and rollback.

## Release gates
Re-run existing tests, add cross-tenant retrieval and deduplication tests, verify mobile and browser, verify authorization and RLS in isolated database, confirm no paid external calls, preserve rollback commit and obtain release approval. Historical results are not fresh test evidence.

## Proposed improvements
Coverage dashboard, evidence-linked alerts, complaint deduplication, audit trail, model abstention, accessibility and Arabic RTL. No automatic production deployment.

## Stage G: provisional next-stage development (2026-12-22)
The project continuity roadmap identifies G as coverage-denominator-linked ESQI, dashboard/mobile, government and retail scenarios. User requested proceeding with the next stage while Stage 6's independent review/security gates remain pending. Build the synthetic coverage-ledger and preview only; no formal Stage 6 closure or release. See core_v2_stage7_report.md. No numbered Stage 8/9 scope inferred beyond the continuity roadmap.
