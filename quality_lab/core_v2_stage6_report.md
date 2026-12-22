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

## Follow-up: 2026-12-22
- Previous true BGE run [50898014193](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50898014193): lexical R@1/R@3/MRR = 0, dense = 1.0 on four synthetic queries; hybrid was not measured.
- Run [50989168172](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50989168172) failed because the old pinned revision lacked safetensors. Official BAAI [revision 694b615](https://huggingface.co/BAAI/bge-m3/tree/694b61558aea4ae2512ed8d0e189d5cf8adc2259) has [2.27 GB safetensors](https://huggingface.co/BAAI/bge-m3/blob/694b61558aea4ae2512ed8d0e189d5cf8adc2259/model.safetensors); SHA256 993b2248881724788dcab8c644a91dfd63584b6e5604ff2037cb5541e1e38e7e. MIT model-card metadata, not a full legal review. Download only JSON/tokenizer/safetensors, verify digest before local-only load, never fall back to pickle. No paid inference.
- Compare all three ranking modes, explicitly reject unauthorized returned evidence and guard model inputs. The four query reference cases remain diagnostic only. Add twelve hand-authored pair diagnostics (six positive, six negative), fixed threshold 0.80 declared before execution. Scores and confusion matrix are diagnostic only, not a calibrated deduplication threshold or production release criterion. Record elapsed times and peak process RSS; no real customer data.
- Security audit [50989226706](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50989226706) found Pillow 13.0.0 CVE-2026-137940. The [maintainer advisory](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9) identifies 13.1.0 as patched. As of this review [PyPI](https://pypi.org/project/pillow/) lists 13.0.0, and upstream [release tracking](https://github.com/python-pillow/Pillow/issues/10276) schedules 13.1.0 for 2027-01-02. Keep full audit blocking; do not downgrade, suppress vulnerability, or claim a fix until release and fresh audit pass. Restricted BGE runner has no Streamlit/Pillow requirement. Production unchanged.
- Await actual fresh CI results. Stage 6 remains open: independent reviewed evaluation and dependency gate are outstanding.

## Verified evidence from 54be46ab
- [Regression 50996260430](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50996260430): 187 executions (182 unique names), 0 failures. [Browser 50996260390](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50996260390) passed.
- [BGE 50996260600](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50996260600): digest verified, 2,271,064,456 bytes. Four queries: lexical R@1/R@3/MRR 0; dense 1/1/1; hybrid 1/1/1. Pair diagnostic 12 cases, fixed 0.80: TP 0, FP 2, TN 4, FN 6, F1 0, accuracy 33.3%. Dense search is not duplicate identification.
- [Security 50996260374](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50996260374): same Pillow CVE, full dependency gate remains failing.

## Next experimental review candidate
- Add specific issue hints + conservative cosine floor 0.45 for HUMAN review queues only. Mismatched issue types are not flagged; unclear and conflicting intents abstain. Never remove, merge, suppress or alter complaint records. Exact source-ID dedup remains unchanged.
- Previous 12 pairs become development cases. New 24-case balanced forward challenge (12 same operational issue, 12 different, including difficult negatives and mixed intent) is hand-authored synthetic, not independently reviewed. No claimed human labels or production performance. Exact normalized overlap with development texts rejected. Compare fixed 0.80 cosine and review candidate on identical embeddings, report precision, recall, F1, confusion matrix and abstentions. Scores not to be interpreted as proof of same incident.
- This candidate is lab only, not wired to live risk or ingestion. No deployment, paid service, or production access. Await measured results. Independent human-reviewed, authorized sample and security gate still required.
