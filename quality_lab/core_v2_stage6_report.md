# Stage 6/9 — scoped semantic retrieval development (2026-12-22)

Branch: `feature/estibaq-ai-core-v2`. This stage is experimental and does not authorize deployment.

## Verified baseline
- At commit `372fdb9e1d82f9af9cacd19bbfef4ccdced090a3`, regression GitHub Actions run `50920419089` reports **178 test executions**, 0 failures, 1.276 seconds. Historical evidence only; some imports may duplicate unittest classes.
- Browser workflow run `50920419180` passed. These results predate stage-6 changes.
- Existing `core_semantic.py` and `core_hybrid_retrieval.py` already implement scope-filtered dense retrieval and RRF; do not rebuild them.

## Changes
1. Added `quality_lab/core_retrieval_eval.py` for lexical, dense and hybrid rankings using identical synthetic queries and Recall@1, Recall@K, MRR@K.
2. Added `test_core_retrieval_eval.py` with access-filtering, invalid-parameter, no-encoder-on-denial and isolation coverage.
3. Updated `.github/workflows/core-v2-bge-eval.yml` to require safetensors and evaluate all three retrieval modes. Model revision remains pinned. Workflow is restricted to branch and relevant paths.

## Review and release gates
- New CI results are required before claiming all tests passed after changes.
- BGE-M3 evaluation contains four synthetic diagnostics only. These are **not** a reviewed independent benchmark, and results must not be used to claim production semantic recall or model accuracy.
- Current model loading uses no remote code and requests safetensors; actual artifact format and final CI download outcome require verification.
- Existing Streamlit authentication uses a shared admin password from secrets and a per-session flag. Tenant access adapters require a trusted principal and an independently enforced membership lookup. Synthetic checks do not prove production authentication or database RLS.
- Never commit live keys, service-role credentials, real customer data, or model weights. Keep `main`, production databases and public deployments unchanged.
- No external paid inference or live alerts were requested or enabled for this stage.
