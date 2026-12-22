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

## Verified results from 5ccd4893
- [Regression 50997308720](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50997308720): 195 executions (190 unique names), 0 failures. [Browser 50997308653](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50997308653) passed.
- [BGE 50997308610](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50997308610): diagnostic 24 new synthetic pairs (12 positive, 12 negative); baseline TP=1 FP=0 TN=12 FN=11, F1=0.153846; review candidate TP=9 FP=0 TN=12 FN=3, F1=0.857143, 8 abstentions, flag accuracy 0.875. Same model, identical embeddings, no automatic merge. Not independently reviewed. Prior 12 development: candidate TP=5 FP=0 TN=6 FN=1; F1=0.909091. Do not treat abstention as proof of distinct incident; these are binary *flag* metrics only.
- [Security 50997308691](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50997308691): unresolved Pillow 13.0.0 CVE, static scan passed. Independent reviewed challenge and security gate remain open.

## Incident vs shared issue: experimental separation
- Add a scoped incident-review adapter. The candidate distinguishes shared operational issue (specific issue hint + BGE) from possible same incident (matching independently supplied, verified event token in same authority namespace). Distinct verified references in the same namespace are separate; missing or incomparable references mean unresolved. Author identity, raw incident_token and similar wording are not proof of the same incident. Real verified-source adapters and authentication remain future work; the lab uses synthetic fixtures only.
- Exact source-ID intake and existing risk denominators preserved, even when multiple records reference the same event. No automatic suppression, merging or deletion. Optional pipeline output requires explicit opt-in; production unchanged.
- Diagnostic: 16 input rows, including exact repeat, foreign/live rows and conflicting source key. 11 accepted, 9 have synthetic verified event references, 55 pairs (4 matching, 32 distinct reference, 19 unresolved). Actual shared-issue suggestions from the BGE run must be checked in logs. Tests cover scoped callbacks, missing/foreign evidence, same author/different event, multiple issue types for same event, no automatic changes to risk, limits and invalid vectors. No paid calls.
- Preserve prior benchmarks unchanged. On completion record actual runs; Stage 6 still requires a larger independently reviewed sample, implicit dialect improvements and successful full dependency audit.

## Verified incident separation from 4394e85b
- [Regression 50998375241](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50998375241): 208 executions (203 unique names), 0 failures. [Browser 50998375162](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50998375162) passed.
- [BGE 50998375216](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50998375216): 11 accepted synthetic complaints, 55 possible pairs, 4 matching scoped event references, 32 different, 19 unresolved. Eight shared-issue links: 2 same reference, 3 different, 3 unresolved. Two matching event-reference pairs had different issue hints. No merge. Prior 24-pair diagnostic unchanged (F1 0.857143).
- [Security 50998375147](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50998375147): Pillow CVE still unresolved; static scan passed.

## Saudi dialect issue v2 (experimental, prior v1 unchanged)
- Extend context + problem signals for Saudi idioms (implicit delay, ignored support, refund, technical, charge, delivery completeness, damage, login). Ambiguous/negated/resolved/hearsay/mixed text abstains. Sarcasm/praise is only a review signal, never confirmed sentiment. No verified root-cause or risk inference.
- New forward diagnostic: 32 hand-authored pairs (16 same operational issue, 16 different/unknown), 64 utterances with explicit draft issue labels; both models share BGE embeddings and fixed 0.45 review floor. Compare F1, precision, recall, abstentions, utterance hint agreement and false hints on unknowns. Exact normalized overlap rejected against earlier 12+24 pair fixtures and Saudi draft texts. Same author designed rules and synthetic data; no independent human review, no real customer claims. Do not present as production accuracy.
- Optional lab pipeline output, with explicit opt-in. Existing risk counts, incident evidence, sentiment, intake and alerts remain unchanged. No auto merge, no auto alert, no paid inference or production changes. Await actual logs and reviewed independent data.

## Verified Saudi dialect results from cbf4cd2f
- [Regression 50999764696](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50999764696): 219 test executions (214 unique names), 0 failures, 1.400 seconds. Tenant/role isolation, denied evidence, learning regression/leakage/unreviewed data gates, and opt-in dialect preview tests passed. This does not establish production RLS or validate autonomous learning in production.
- [Browser 50999764830](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50999764830) passed.
- [BGE 50999764707](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50999764707) succeeded; model digest verified, 2,271,064,456 bytes. Four synthetic retrieval queries: lexical R@1/R@3/MRR=0/0/0; dense=1/1/1; hybrid=1/1/1.
- 32 new synthetic pairs (16 same issue, 16 different/unknown); 64 utterances (52 known label, 12 unknown). V1 TP=0 FP=4 TN=12 FN=16, precision/recall/F1=0/0/0, flag accuracy 37.5%, abstentions 27. V2 TP=12 FP=1 TN=15 FN=4, precision 92.3077%, recall 75%, F1 82.7586%, flag accuracy 84.375%, abstentions 17. Utterance exact agreement V1 37.5%, V2 89.0625%; false hints on unknown 5 vs 1. Shared BGE embeddings, fixed review floor 0.45. Diagnostic author also designed rules, not a reviewed independent benchmark.
- V2 false flag sd18 (negation); missed positives sd01 implicit delay, sd04/sd06 implicit support, sd09 technical dialect. Preserve these cases for regression and test any later improvement on a fresh separately reviewed set. Abstentions are not proof of a distinct incident.
- [Security 50999764624](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50999764624): one known vulnerability, Pillow 13.0.0 CVE-2026-137940; static scan reported no issues. Full audit remains blocking.
- Main remained f04baefec3853bc1c00f9bada1516f1b23bdaca0. No production changes or paid inference. Stage 6 stays open pending security clearance, independent authorized reviewed sample, and stronger negation handling without reusing evaluation examples as holdout.

## Saudi dialect v3 — known-case regression
- Retain V1/V2, add separate version V3 with narrowly scoped negated-defect and unconfirmed-claim vetoes, more context-bound delay/support/app signals, score validation, and explicit lab pipeline opt-in. No sentiment, risk, alert or incident changes.
- Reuse the identical embeddings and fixed 0.45 review floor on the 32 previously seen pairs. Five observed V2 failures are now regression assertions, not holdout. Separate unit tests cover polarity minimal pairs, missing expected service, hypothetical/hearsay, no context, mixed claims, sarcasm review-only, score validation, synthetic-only input, tenant isolation and no risk change. Local targeted run: 22 executions, 0 failures (11 new methods, 11 existing).
- `core_v2_stage6_review_protocol.md` specifies the proposed independent evaluation acceptance process; no authorized real sample or independent human labels have been obtained. The new comparison is a development diagnostic, not a production metric. Await fresh BGE, regression, browser and security workflow logs.

## Verified V3 regression evidence from c88bd7eb
- [Regression 51024279823](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51024279823): 230 test executions (225 unique names), zero failures, 1.354s. Explicit V3 opt-in, tenant isolation, unchanged risk and baseline compatibility passed. [Browser 51024279843](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51024279843) passed.
- [BGE 51024279871](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51024279871): actual pinned BGE-M3 checksum confirmed, 2,271,064,456 bytes. Four synthetic retrieval queries: lexical R@1/R@3/MRR=0/0/0, dense=1/1/1, hybrid=1/1/1.
- On the **same 32 known synthetic pairs** (16 positive and 16 negative/unknown), V2 TP=12 FP=1 TN=15 FN=4, precision=92.3077%, recall=75%, F1=82.7586%, flag accuracy=84.375%, abstentions=17. V3 TP=16 FP=0 TN=16 FN=0, precision/recall/F1/flag accuracy=100%, abstentions=13, coverage=59.375%. All five prior pair flag errors resolved on regression, not independent evidence. 13 abstentions are not proof of different issues. Utterance label agreement 63/64 (98.4375%); one remaining cancellation-issue hint missed (sd29 right); zero false hints on 12 unknown labels. Same scores and threshold. No automatic alert, merge or confirmed incident.
- [Security 51024279951](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51024279951): static scan no issues; dependency check still failed on Pillow 13.0.0 CVE-2026-137940. Do not bypass gate.
- Independent human-reviewed evaluation remains unperformed. The target of 200 pairs in the separate protocol is proposed only. Do not use the known 32 pairs to claim market accuracy, or repeatedly tune on them as independent evidence. Main remained f04baefec3853bc1c00f9bada1516f1b23bdaca0; no production changes or paid services. Stage 6 not approved.

## Independent semantic holdout workflow (implementation; no independent data yet)
- Add `quality_lab/core_pair_holdout.py` and 15 synthetic-only unit tests. Freeze a scoped holdout manifest with SHA256 and required exclusion coverage for training, development and prior evaluation. Reject duplicate case IDs, groups, exact normalized texts, non-synthetic records, missing rights/source metadata and conflicting reviewer/steward/model-author identities.
- Provide a blind per-reviewer packet with only opaque case ID and two texts. Require two complete distinct assigned reviews; require adjudication of all disagreements; preserve original review labels and freeze gold with a second digest. No model callbacks before scoped manifest, gold, class coverage and attested model identity gates.
- Compare V2/V3 on the same locally supplied embeddings, but output aggregates only, including actual definite/uncertain counts, source count and reviewer agreement. Uncertain flags are never counted as false positives. No alert/merge, no production, no network/I/O in module. Existing BGE synthetic-only gate remains intact.
- Tests use fabricated records, identities, and vector stubs: 15 local tests pass. This proves behavior of the software contract only, not verified reviewers, independent labels, data rights, production authentication or actual BGE results. Real data remain blocked. Await GitHub regression and security checks. No new BGE diagnostic is claimed or rerun for this workflow-only change.

## Verified holdout workflow evidence from 512e7005
- [Regression 51025658261](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51025658261): 245 executions (240 unique names), zero failures, 2.308s; all 15 new holdout tests passed, including uncertain flags excluded from the definite-class confusion matrix. [Browser 51025658222](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51025658222) passed.
- [Security 51025660348](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51025660348): dependency gate failed on Pillow 13.0.0 CVE-2026-137940; static scan reported no issues. Do not bypass.
- No new actual BGE execution was necessary for this preparation-only change. The previous verified BGE known-case run 51024279871 remains historical, not independent performance. No real samples were ingested, no labels independently reviewed and no paid calls. Main remained f04baefec3853bc1c00f9bada1516f1b23bdaca0.
- [Source candidate inventory](core_v2_stage6_source_candidates.md) records research materials and limitations; none constitutes an admitted holdout. A documented source permission, appropriate handling environment and independent human reviewers are still required.


## External general Arabic STS diagnostic — verified 25089c38efbd1e75e263590ec91a849b3db54f8e
Publisher: [SILMA dataset card](https://huggingface.co/datasets/silma-ai/silma-arabic-english-sts-dataset-v1.0), publisher-declared Apache-2.0, general Arabic sentence pairs with similarity scores. Card describes human-annotated scores, but Arabic-side human review/provenance and model pretraining overlap are not independently verified. Not Saudi customer data, same-operational-issue labels, ranked retrieval or qualifying Estibaq independent human holdout. No training, no raw texts committed, no production or paid services.

Actual [external BGE diagnostic 51086160397](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51086160397/job/157743805956):
- Source revision [18856908c58bc3779ad089ec327093c8761d2523](https://huggingface.co/datasets/silma-ai/silma-arabic-english-sts-dataset-v1.0/commit/18856908c58bc3779ad089ec327093c8761d2523), Arabic-Arabic parquet, published SHA256 1f6f56b25a9611917e5826ff07bbacbc773039612384ea42f7e53134b0c5e274 verified, bytes 1,028,253. Actual rows 11,512; 144 normalized identical-text rows, 5,668 duplicate rows (including reversed), 128 conflicting rows excluded; 5,572 eligible unique pairs across bins. Checked 1,318 normalized prior texts from named local corpora and inline earlier BGE challenge; no exact prior overlap reported. This does not establish absence of near paraphrase or BGE pretraining contamination.
- Deterministic 50 pairs per fixed score bin, 250 total with 500 distinct normalized sentences; 3 skipped due to already selected text. Selection digest c09fa3bff3313cd9000f639e245eedc452c2542a9983e87728fc4dfd4fd4d320. Bins eligible 886,859,959,1564,1304, sampled 50 each. Stratified sample, not natural-frequency population.
- BAAI/bge-m3 revision 694b61558aea4ae2512ed8d0e189d5cf8adc2259, exact SHA256 993b2248881724788dcab8c644a91dfd63584b6e5604ff2037cb5541e1e38e7e verified; weight bytes 2,271,064,456; 1,024 embedding dimensions. No paid inference, fixed max token length 256. CPU job measured total 77.768 s including downloads and setup, peak RSS 3,072,772 KiB (not per-request latency).
- Fixed gold/prediction thresholds 0.8; 50 gold positives and 200 negatives. Token Jaccard, cosine, 50/50 Jaccard + nonnegative cosine; score fusion here is distinct from retrieval reciprocal rank fusion. No threshold tuning or training.

| Pair score | Pearson | Spearman | TP | FP | TN | FN | Precision | Recall | F1 | Accuracy |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Lexical | .570496 | .590415 | 0 | 1 | 199 | 50 | 0 | 0 | 0 | .796 |
| BGE-M3 | .716686 | .724427 | 33 | 46 | 154 | 17 | .417722 | .660000 | .511628 | .748 |
| Fixed score hybrid | .680520 | .691349 | 5 | 4 | 196 | 45 | .555556 | .100000 | .169492 | .804 |

Dense had the best correlation and F1 under this fixed threshold, but 46 false flags and 17 missed high-score pairs. Hybrid higher accuracy reflects dominant negative class and low recall; majority-negative baseline accuracy 80%, F1 0. Do not infer hybrid superiority from accuracy or calibrate on this already observed sample and re-label as independent. General STS metrics not complaint matching accuracy or retrieval R@k. Original independent Saudi pairs added: 0; documented 0/200 unchanged. No actual dissertation import.

Other actual evidence:
- Local 15/15 synthetic code-contract unit tests, compileall passed.
- [Regression 51086160153](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51086160153/job/157743812623): 601 executions, 596 distinct identifiers, all passed, 12.607 s.
- [Browser 51086160506](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51086160506/job/157743807266) previous lab preview passed desktop 1280x800 and mobile 390x844.
- [Security 51086160010](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51086160010/job/157743804136): Bandit 0 low/medium/high, one known Pillow 13.0.0 CVE-2026-137940 fails dependency audit; no suppression.
- Main verified unchanged f04baefec3853bc1c00f9bada1516f1b23bdaca0. Stage 6/G remain unapproved. Next: actual independent reviewer pipeline with authorized Saudi complaint-specific pairs; if testing thresholds, reserve separately unseen data with text/group disjointness and keep current result immutable.


## General Arabic STS development-only calibration — verified 029c5e3a2d4e77d47f585f549be94027d8a65dea
Actual [calibration run 51087724385](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51087724385/job/157749253868). Reused publisher-declared Apache-2.0 SILMA source revision 18856908c58bc3779ad089ec327093c8761d2523, SHA256 1f6f56b25a9611917e5826ff07bbacbc773039612384ea42f7e53134b0c5e274, 1,028,253 bytes, 11,512 rows; verified exact previous 250-pair manifest digest c09fa3bff3313cd9000f639e245eedc452c2542a9983e87728fc4dfd4fd4d320 unchanged. Excluded local prior normalized text inventory (1,318), old sample and near lexical matches (character trigram Jaccard >=.85); excluded 972 source rows before new development selection and 1,628 before new test selection (cumulative including dev). New dev 250 pairs, 500 distinct normalized texts, manifest be025fab0c9929134452a35d19400818fffb2d4d4bdfd4a0d723060557504df4; new unseen-for-calibration evaluation 250 pairs, 500 distinct normalized texts, manifest cb314e1d6baa896a7283fc8108224e31f92340e0b8e161541f2df308292b7a5a. Each split 50 per label bin, 50 gold >=.8 and 200 below, normalized exact overlap across three samples zero, lexical cross-split near gate passed. Source has no real complaint event/group IDs; no proof of cross-split semantic or BGE pretraining independence, and not a natural prevalence sample. No raw sentence/embedding export.
Frozen BGE-M3 verified revision 694b61558aea4ae2512ed8d0e189d5cf8adc2259 SHA256 993b2248881724788dcab8c644a91dfd63584b6e5604ff2037cb5541e1e38e7e, 2,271,064,456 weight bytes, 1024 dimensions. CPU elapsed including setup/download and both samples 71.702s, peak RSS 3,126,256 KiB (not request latency). Threshold grid .40–.96 step .02 optimized F1 on dev only; hybrid tested .25/.50/.75 dense score weights. Conservative policy requires dev precision >=.70, max recall. Frozen policy printed before evaluation.
- Dev dense selected .80 (precision .50, recall .80, F1 .615385, 40 TP/40 FP); calibrated hybrid dense weight .75, threshold .70 (precision .486842, recall .74, F1 .587302, 37 TP/39 FP), versus original hybrid F1 .275862. Dev conservative .88 (precision .71875, recall .46, F1 .560976; 23 TP/9 FP).
- Actual **new evaluation** comparison, before/after on the same 250 test pairs (not re-fit):

| Pair policy | Threshold | TP | FP | TN | FN | Precision | Recall | F1 | Accuracy |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Lexical fixed | .80 | 0 | 0 | 200 | 50 | 0 | 0 | 0 | .800 |
| Dense fixed + calibrated (identical) | .80 | 38 | 35 | 165 | 12 | .520548 | .760 | .617886 | .812 |
| Hybrid fixed (50% dense) | .80 | 3 | 1 | 199 | 47 | .750000 | .060 | .111111 | .808 |
| Hybrid calibrated (75% dense) | .70 | 28 | 32 | 168 | 22 | .466667 | .560 | .509091 | .784 |
| Dense conservative | .88 | 18 | 10 | 190 | 32 | .642857 | .360 | .461538 | .832 |

The best F1 on evaluation is unmodified dense .80; calibration did not improve dense on this same sample. Higher dense F1 than the earlier 250-pair result reflects different samples and cannot be attributed to calibration. Hybrid F1 improved vs fixed hybrid on same sample but still below dense. Conservative false positives 35->10 (71.4% fewer), recall .76->.36 and precision .642857 fails planned .70 floor on evaluation; do not promote it. Majority-negative baseline accuracy .80 illustrates accuracy limitations. No production threshold, complaint match accuracy, new independent Saudi human-reviewed pairs or training is claimed. Subsequent tuning on this evaluation would invalidate its unseen status.

Other actual evidence:
- Local 31/31 targeted unit tests passed, 16 new methods; compileall passed.
- [Regression 51087724252](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51087724252/job/157749252381): 617 executions, 612 distinct names, all passed (10.527s).
- [Browser 51087724273](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51087724273/job/157749252863) existing lab preview passed desktop 1280x800 and mobile 390x844.
- [Security 51087724305](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51087724305/job/157749252697): Bandit 0 low/medium/high; Pillow 13.0.0 CVE-2026-137940 dependency audit fails; no suppression.
- Main unchanged f04baefec3853bc1c00f9bada1516f1b23bdaca0; 0/200 actual independent complaint-specific reviewed pairs last documented, no thesis import, production or paid activation. Stage 6 and G unapproved. Next priority authorized complaint-specific independent human review; do not repeat/tune on the observed general STS evaluation and report it as new unseen evidence.


## Private independent review intake preflight — 2e3c7d26be308347016adf456adc76e9622fc1ce
- Implemented fixed character-trigram Jaccard >=85% cross-case and exclusion-partition lexical screen. The CSV importer blocks hits before preparing packets, including training, development and prior evaluation; similarities within one candidate pair are allowed. A private 0600 report contains opaque IDs and score only; stdout shows counts. No semantic/pretraining independence proof, no proof of complete exclusions or reviewer identities. Added progress command for incomplete/absent reviewer files: verifies IDs/text and labels; prints completion counts only, no model output, gold or label breakdown. Finalization and adjudication remain mandatory.
- Human handoff in [Arabic coordinator instructions](review_templates/human_review_handoff_ar.md). Separate suggested 20-pair procedure pilot; subsequent candidate pool target 200 eligible pairs, 240 proposed only as buffer. No actual human-authored candidate, review or source permission supplied. Independent accepted pair count remains 0/200. No new BGE evaluation or model training was performed.
- Local 33/33 targeted tests passed (8 added for near overlap, within-pair allowance, partial counts, tamper/digest/invalid-label gates and no premature certification); compileall passed.
- [Regression 51100359176](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51100359176/job/157793582121): 625 executions (620 distinct names), no failures, 7.361s; all 8 new tests passed.
- [Browser 51100359706](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51100359706/job/157793583006): in_progress, no conclusion yet at time of this report; no fresh browser pass claimed.
- [Security 51100359220](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51100359220/job/157793582116): one known vulnerability Pillow 13.0.0 CVE-2026-137940, no fix-version listed by this audit, fail. Bandit 0 low, medium and high. No suppression.
- Main verified unchanged f04baefec3853bc1c00f9bada1516f1b23bdaca0. Stage 6/G not approved; production, paid service and raw thesis data unchanged. Next: external human author/reviewer recruitment or authorized separately approved real-data arrangement. 
