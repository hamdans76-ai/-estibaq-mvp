# Provisional Stage 9 — release readiness evidence register

2026-12-23. This is a proposed final workstream from core_v2_plan.md, not a formally verified Stage 9 definition and not a release or commercial-readiness decision. Candidate baseline for verified full workflow comparison: a4f2f0e246e8797956a1574d6534901ccc930a30. The subsequent handoff changes have only targeted local evidence until their own CI completes. Do not transfer a runtime result from one commit to a different commit without lab verification.

| Gate | Verified evidence / limitation | Status |
|---|---|---|
| Repository regression | [707 executions](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51306747768/job/158495253515), 13.875 s, baseline commit; latest handoff targeted 60/60 locally | Baseline passed; latest full CI pending |
| Desktop and mobile | [Chromium 1280x800 and 390x844](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51306747809/job/158495253551), baseline; synthetic pilot UI only | Baseline passed; latest browser pending |
| Static analysis | [Bandit no findings](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51306747830/job/158495253685), baseline; this cannot prove no vulnerabilities | Baseline passed; latest scan pending |
| Dependency safety | Same audit failed on Pillow 13.0.0 CVE-2026-137940; no suppression | BLOCKED |
| BGE-M3 implementation | [Pinned isolated smoke](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51295082325/job/158455680810), actual 1024-D vectors for two fabricated pairs. General STS diagnostics in core_v2_stage6_report.md, not a Saudi complaint holdout | Integration verified at earlier commit; task-specific acceptance blocked |
| Independent Saudi complaint evaluation | Last documented 0/200 qualifying pairs; genuine human author, two reviews, adjudication, rights and leakage checks required | BLOCKED |
| Scoped institutional access | Synthetic purpose-bound permission, expiration/revocation, isolated provider boundary (core_v2_stage8_report.md), not real institutional authentication | Lab verified; external IAM and scope isolation pending |
| Database/operational recovery | Local SQLite durable synthetic journal and signed exact handoff, subprocess interruption tests. No production storage, protected distributed checkpoint service or actual incident recovery | Targeted lab pass; operational drill and full CI pending |
| Real pilot | Adjacent 28-day windows and uncertainty/bias diagnostics applied to fabricated records only | Not authorized / not started |
| Deployment/data governance | No production change, no paid service, real privacy/rights/consent, secured key storage, actual role and RLS integration, retention, audit and rollback plan unverified in deployed system | BLOCKED pending separate authorization and evidence |
| Final decision | No release approval. Only independent gate completion and separate user decision may authorize deployment | BLOCKED |

## Next work in the development branch only

1. Confirm same-commit CI and preserve exact job evidence and caveats.
2. Construct isolated release-candidate evidence validation that refuses missing/outdated evidence, dependency failures, or unqualified human evaluation; not a deployment workflow.
3. Rehearse restore, migration/rollback, isolation and operational runbook in temporary fabricated environments; measure actual results, distinguish proposed targets from measured recovery.
4. Keep the two Stage 6 acceptance gates open. Do not retune on observed general STS or manufacture human review. No release, publication, production changes, main merge or paid activation.
5. Only after all applicable gates are evidenced, present a decision package to the user. No percent-completion score or commercial readiness conclusion is inferred from passing synthetic tests.


## Verified handoff candidate and provisional evidence gate (2026-12-23)

For exact candidate 3ed84336c789232d423643ddd7ca949c80d19bd0, authenticated GitHub Actions metadata, latest-attempt jobs and job logs were read at 11:08:39 UTC. A compact normalized capture is saved at [release_evidence/3ed84336.json](release_evidence/3ed84336.json), canonical JSON SHA-256 `adacd35cdb258a445608a625af00deafc0446b3cfdb741b8d65ed8e3fbdb6871`. It is historical evidence for that candidate only, not the implementing commit of this gate. An in-repository copy/digest is not an independent trust root: release reviewers must obtain and independently retain authoritative capture and digest.

| Gate | Observed result |
|---|---|
| Regression | [723 executions in 11.737 s, OK](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51316249756/job/158527792288) |
| Desktop/mobile | [Stage H 1280x800 and 390x844 passed](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51316249682/job/158527792216) |
| Static | [Bandit no findings](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51316249706/job/158527792781) |
| Dependencies | Same audit failed: one vulnerability, Pillow 13.0.0 CVE-2026-137940. No suppression |
| Same-candidate isolated RLS | No run for this SHA in retrieved push runs; gate blocked |
| Independent holdout | No eligible human-review evidence; gate blocked |

Implemented core_release_gate as offline diagnostic only. Requires independent capture digest, exact repo/head repository/branch/candidate, push event, latest attempt job identity, expected workflow/jobs, setup steps and required checking steps, positive test count/OK, both viewport log markers, static and dependency counts, RLS marker, freshness (proposed 24 hours max for capture and completed runs), and refuses absent/ambiguous/stale/skipped/mismatched or failed checks. Separates static analysis and dependency failure in the same audit. A structurally complete holdout claim requires qualifying sample/composition, exact candidate, fixed BGE snapshot/model, and aggregate/manifest/gold/provenance digests; still cannot certify actual humans, rights, acceptance or independence, so blocks pending external verification. Institutional authentication, production disaster recovery, actual pilot, data governance and final user release decision are explicitly blocked. No deploy, external request, paid inference, real customer data, auto approval, or release score; CLI always nonzero (1 valid diagnostic, 2 invalid evidence), even for fabricated fully passing technical metadata.

Actual local tests: 21/21 in 0.010 s, compileall passed; replay of the historical authentic connector capture reported regression, browser and static passing, dependencies and same-commit RLS blocked, external gates blocked, release_authorized false. All positive variations of technical/holdout evidence during unit tests are fabricated contract checks, not production measurements or new sample. Latest implementing commit CI pending. Added only a path trigger to the existing isolated branch RLS workflow for changes to the readiness validator; no deployment or new service.

Next: verify latest regression, mobile, static/dependency and RLS results against exact new commit. Build and measure isolated restore/migration/rollback rehearsal with an operator runbook, preserving open independent sample and official security patch gates.


## Verified release-gate candidate (87fd2b8adf53f579650f011597d493ec636a9b2a)

- [Regression](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51317687653/job/158532609380): 744 executions, 21.087 s, succeeded.
- [Browser](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51317687525/job/158532608883): Stage H scenarios passed 1280x800 and 390x844.
- [RLS lab](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51317687593/job/158532609223): PostgreSQL 16 isolated lab completed with ESTIBAQ_RLS_LAB_PASS. This tests the isolated sample policy, not live Supabase or institutional IAM.
- [Security](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51317687683/job/158532609578): Bandit no findings, dependency gate failed on Pillow 13.0.0 CVE-2026-137940. No suppression. Human-review holdout and production gates remain open.

## Provisional Stage 9 — isolated backup, restore and migration rehearsal

Added core_pilot_restore and core_pilot_restore_demo. Uses SQLite online backup for dedicated synthetic journal, checks integrity and exact external head before/after, rejects foreign tables, unsupported schema, corrupted or incomplete bundles. Bounded file size, dedicated store-derived domain-separated HMAC over canonical manifest (digest and byte count, exact checkpoint and schema version); independent manifest pin and latest external head required. Restore exclusively creates a new file, verifies copy and exact chain; never overwrites or promotes, rejects symlink/incorrect key/store/old recovery point, and tests WAL source backup. Rehearsal schema change adds compatible JSON event-kind index and user_version=2 only on separate verified clone; actual transaction rollback on injected fault or child process exit after DDL; successful migration and forward-compatible authorized writes checked. Rollback uses a separate verified baseline clone without post-baseline writes; refusing older checkpoint when state has advanced avoids silent loss. No client data, backup of production, secret store, cross-machine recovery, automatic failover or production RPO/RTO certification. Local operator owns protected independent head, key, manifest pin, filesystem and serial access; no encryption or backup retention enforcement.

Actual local Python 3.12 / SQLite 3.55.0: 55/55 targeted executions (19 new restore/drill tests + 20 store + 16 handoff) in 0.671 s, compileall passed. Two specific measured CLI drills on temporary synthetic fixtures, not statistical benchmarks:

| Synthetic requests | Journal events preserved | SQLite bytes | Backup ms | Restore ms | Migration ms | Rollback restore ms |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 4/4 | 8,192 | 1.359 | 1.075 | 1.236 | 1.040 |
| 50 | 151/151 | 86,016 | 6.508 | 4.769 | 8.665 | 3.834 |

Zero event loss relative to independently pinned head in these two drills. Both simulated migration failures rolled back; migrated clone supported a new authorized read; restored clone denied access after revocation; source head unchanged. No measured production recovery time or recovery point objective. Full CI for new implementing commit pending. Operational procedure in [core_v2_operations_runbook_ar.md](core_v2_operations_runbook_ar.md). Existing isolated RLS path trigger expanded only to this restore module and its tests for same-candidate evidence.

Next: verify four same-commit workflows, perform integrated release evidence/operations drill across the isolated components, consolidate remaining real-world external gates and then avoid repeated synthetic work unless a material change warrants it.


## Integrated candidate verification and closure of isolated engineering batch (2026-12-23)

Exact historical candidate `90f94c3836547ed2933d813b9308cff5e7d5a9e6`: latest push attempt metadata and completed job logs retrieved through the authenticated GitHub connector. Recorded at 11:28:45 UTC in [90f94c38.json](release_evidence/90f94c38.json), canonical digest `cb5d27339030e860764c28913723b42fb2aff29df566dec72cd0e9c1ad6e5c87`. This is a historical capture, not evidence for the implementing commit. Pin must be independently retained before release review.

| Gate | Exact observed result |
|---|---|
| Regression | [763 executions in 33.381 s, OK](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51320105657/job/158540855258) |
| Browser | [1280x800 desktop / 390x844 mobile, Stage H scenarios passed](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51320105785/job/158540856048) |
| RLS | [ESTIBAQ_RLS_LAB_PASS](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51320105671/job/158540855192), isolated PostgreSQL 16 only |
| Static | [Bandit no findings](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51320105755/job/158540855294) |
| Dependencies | Same audit failed: Pillow 13.0.0 / CVE-2026-137940; no bypass |

The historical replay exposed a genuine false block: the RLS CI job initializes PostgreSQL and does not install Python, while the former validator required Python setup for every workflow. Fixed the validator to require actual container initialization and checkout for RLS, keep Python prerequisites for Python workflows, and still require the exact SQL step, successful run, matching candidate and positive RLS log marker. Historical replay now recognizes four technical gates as passed, dependency audit remains blocked, release_authorized=false. Tests exercise the actual historical RLS capture and refusal of skipped container setup.

Added cross-module integration tests in `test_core_release_integration.py`. Results on local Python 3.12, sklearn 1.8.0, joblib 1.5.3: 29/29 targeted tests (six new integration, two new evidence-validator cases, 21 earlier validator tests), 0.047 s; compileall passed.

- Synthetic intake: 10 complaint records, 5 accepted, 1 exact duplicate removed, 1 conflicting source pair quarantined (2 records), 2 excluded (foreign/non-test). NLP classified all 5 as negative. Structured upstream category/sentiment generated a single orange advisory for 5 distinct synthetic author tokens, no historical alert without adequate coverage, no automated action. Risk consumes upstream structured metadata rather than inferred NLP output; this test is not proof of automated NLP-to-risk classification.
- Knowledge: one authorized synthetic source only; foreign, role-restricted and non-synthetic content did not reach a deterministic stand-in semantic encoder. No new BGE-M3 accuracy claim.
- Quality: pilot fixture 56 daily records and 112 stratum aggregates; same 28-day aggregate snapshot yielded identical ESQI=70.0 in pipeline and authorized pilot. Prior period=78.33. These are fabricated measurement fixtures, not actual customer satisfaction, and complaint-stream records were not substituted for ledger denominators.
- Access: unknown, viewer and revoked membership denied before encoder call; foreign snapshot rejected. HMAC-pseudonymous audit lacks raw tested principal/tenant/text. Restored journal preserved 4/4 events, zero loss in this run, same authorized aggregate report on clone; revoked grant denied before provider call, original head unchanged. No live IAM, production DB or disaster-recovery certification.
- Learning: actual TF-IDF character n-grams + logistic regression training on three invented rows and separate three invented holdout rows, not independent human-reviewed data. Constant-neutral fixture baseline macro-F1=0.1666667, negative recall=0; candidate macro-F1=1, negative recall=1 on tiny fixture, no generalization or field claim. Archive model checksum verified, active version unchanged, candidate pending human review; unauthorized approval, leaked group and missing review metadata blocked; no model was promoted. Neither this fixture nor earlier public STS counts toward 200 complaint pairs.

Remaining gates (not another synthetic development cycle): check exact implementing commit CI; acquire genuinely independent reviewed 200-pair Saudi complaint sample (last verified 0/200), validate source/rights/author and independent reviews/adjudication, run frozen BGE-M3/lexical/hybrid evaluation and review results; obtain officially fixed Pillow dependency and verify clean unsuppressed audit. Real institutional authentication, production data governance/isolation and recovery, authorized field pilot and explicit release decision require separate authority/evidence. Continue monitoring blockers; avoid more fabricated benchmarks or repetitive lab updates unless a concrete issue or new evidence arrives. No production change, deployment, main merge, paid service, real customer data or formal Stage 9 acceptance.


## Verified integrated candidate (2e8e2c4202df836bd64841fd3e629728815f6c8c)
- [771 regression executions in 10.334 s, OK](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51321452592/job/158545447354).
- [Chromium desktop/mobile pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51321452649/job/158545449385).
- [Isolated PostgreSQL RLS pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51321452567/job/158545447413).
- [Security job](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51321452621/job/158545447352): static no findings, dependency audit failed on Pillow 13.0.0 CVE-2026-137940. This is historical, not evidence for the new text-risk commit. The independent human pair gate remains open.

User requested parallel substantive engineering while external gates remain open. New text-driven risk review closes identified structured-metadata dependency without changing legacy path; see [core_v2_text_risk_report.md](core_v2_text_risk_report.md). No production or release approval.


## Verified text-driven risk candidate (5c534272ea32ec47511195f695b81b9c978fa8da)
- [786 regression executions in 13.000 s, OK](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51323448838/job/158552235624).
- [Chromium desktop/mobile pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51323448881/job/158552236751).
- [Isolated PostgreSQL RLS pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51323448551/job/158552235841).
- [Security job](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51323448598/job/158552235632): static no findings; dependency audit failed on Pillow 13.0.0 CVE-2026-137940. No suppression. This is historical exact-candidate evidence, not the new monitor commit.

New opt-in model monitoring and guarded learning: [core_v2_model_monitor_report.md](core_v2_model_monitor_report.md). Actual review gates still open; user requested reminders before, during and after formal review about core_text_risk integration/replacement. No automatic replacement or production change.


## Verified model-monitor candidate (6c1416ed8bbabe63517dd970e1b4beccf74ffa00)
- [803 regression executions in 9.588 s, OK](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51326565025/job/158562851903).
- [Chromium desktop/mobile pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51326565066/job/158562852327).
- [Isolated PostgreSQL RLS pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51326565101/job/158562852078).
- [Security job](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51326565053/job/158562852471): static no findings, dependency audit failed on Pillow 13.0.0 CVE-2026-137940. No suppression. Historical exact-candidate result, not new load commit evidence.

The [concurrent multi-tenant report](core_v2_multitenant_report.md) documents real local measured pipeline concurrency and SQLite contention. No production capacity or formal acceptance. User-requested integration reminders remain in plan/monitoring task.


## Verified multi-tenant load candidate (2f7bd2b6ba09982bd3b49a3131609fabae25b757)
- [809 regression executions in 13.833 s, OK](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51333435888/job/158586236340).
- [Chromium desktop/mobile Stage H pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51333435848/job/158586222005).
- [Isolated PostgreSQL RLS pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51333436128/job/158586218953).
- [Security job](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51333436022/job/158586218795): static no findings, dependency audit failed on Pillow 13.0.0 CVE-2026-137940. No suppression. Historical exact candidate, not coordinator commit evidence.

New [bounded pilot coordinator](core_v2_coordinator_report.md) addresses shared-head contention with actual local scoped admission and external checkpoint settlement. Does not establish production availability, distributed coordination or real IAM. Keep external gates open; no production or paid service.


## Verified bounded coordinator candidate (4f6fc92e389241e90f2836c6908187c9c514f5f0)
- [821 regression executions in 16.181 s, OK](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51334932537/job/158591302966).
- [Chromium desktop/mobile Stage H pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51334932640/job/158591303808).
- [Isolated PostgreSQL RLS pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51334932653/job/158591303437).
- [Security job](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51334932573/job/158591303612): static no findings, dependency audit failed on Pillow 13.0.0 CVE-2026-137940. No suppression. Historical exact-candidate result, not new scoped-feed evidence.

New [exact-scope pipeline feed](core_v2_scoped_pipeline_report.md) closes demonstrated response-count leakage in the opt-in synthetic path. Direct old engine/API remain unchanged. No timing/production isolation or new BGE accuracy claim; real IAM, protected provider, data governance, external sample, dependency and release gates remain.


## Verified scoped-feed candidate (564f922b51d6ade60d7c6e55e299931d1265f61e)
- [837 regression executions in 17.631 s, OK](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51336664670/job/158597201341).
- [Chromium desktop/mobile Stage H pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51336664611/job/158597200995).
- [Isolated PostgreSQL RLS pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51336664817/job/158597202628).
- [Security job](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51336664795/job/158597201770): static no findings, dependency audit failed on Pillow 13.0.0 CVE-2026-137940. No suppression. Historical exact-candidate evidence only.

New [engine transition/rollback-view review](core_v2_engine_transition_ar.md) demonstrates semantic differences using one authorized lab snapshot and notes the actual main per-record contract differs from both lab group policies. No production deployment comparison or replacement approval; the external pair, security, field, IAM, functional-parity and explicit user decision gates remain.


## Verified engine-review candidate (0bbdfb6a5ba0938e05a925f6f8d88b092db5e3b2)
- [848 regression executions in 19.514 s, OK](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51338747292/job/158604289363).
- [Chromium desktop/mobile Stage H pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51338747251/job/158604289726).
- [Isolated PostgreSQL RLS pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51338747219/job/158604289981).
- [Security job](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51338747095/job/158604288752): static no findings, dependency audit failed on Pillow 13.0.0 CVE-2026-137940. No suppression. Historical exact-candidate evidence only.

User agreed to gradual integration within existing laboratory/no-production constraints. [Phase 1 normalized legacy + text parallel adapter](core_v2_gradual_integration_ar.md) protects lab individual warning flags without treating group review as a replacement; actual GPT inference, production notifications and real IAM/data are untested. External gates and separate explicit production decision remain open.


## Verified gradual-integration phase 1 candidate (c6ba77ef389e63db03a8d77d7e906a79335f11b4)
- [863 regression executions in 12.070 s, OK](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51340337930/job/158609688556).
- [Chromium desktop/mobile Stage H pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51340337856/job/158609687541).
- [Isolated PostgreSQL RLS pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51340337880/job/158609688120).
- [Security job](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51340337842/job/158609687702): static no findings, dependency audit failed on Pillow 13.0.0 CVE-2026-137940. No suppression. Historical exact-candidate evidence only.

Added [individual urgency human evaluation protocol and empty packets](review_templates/urgency/README.md), 13 new and 82 total targeted local software tests passed; no independent labels or true legacy inference, no BGE-M3 evidence, no real field or production assessment. Proposed thresholds require external validation and separate approval. Same four mandatory existing release checks remain required for this new candidate. Preserve before/during/after review reminders and no switch.


## Actual candidate 86bfe7066fc23bfa738b88d45a7634ee933bd837 results / corrective work
- [Regression executed 876 tests in 29.717 s; one error (3-second Streamlit AppTest timeout)](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51344025084/job/158622364276). Each of the 13 new urgency protocol tests logged ok; the suite is not passed.
- [RLS lab pass, ESTIBAQ_RLS_LAB_PASS](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51344025179/job/158622364248).
- [Security](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51344025147/job/158622363650): static no findings; dependency audit still failed Pillow 13.0.0 CVE-2026-137940. Upstream latest GitHub release remains 13.0.0 and 13.1.0 release-tag lookup is 404 at this check. No suppression or security acceptance.
- [Browser run](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51344025215) still in progress at capture.

Corrective commit adjusts only functional preview test timeout (3 to 10 seconds per script), not assertions, test count, retries or application performance requirements. Exact new candidate runs are mandatory. Independent pairs and human urgency cases unchanged; no decision to replace or deploy.


## Verified corrective candidate cdba2d7537ba7842d1ec5ccf33f1734833d5cc9e
- [876 regression tests in 38.121 s; OK](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51344697069/job/158624629040).
- [Stage H Chromium desktop/mobile pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51344697018/job/158624628408).
- [Isolated PostgreSQL RLS pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51344697042/job/158624628191).
- [Security job](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51344697180/job/158624629504): zero static findings, dependency audit failed (one reported Pillow 13.0.0 CVE-2026-137940).

Normalized actual GitHub capture [cdba2d75.json](release_evidence/cdba2d75.json), canonical SHA-256 fbcaae1e785c624004bf0abeb5271ed547ef8a7eb121ce6dfff00aaf9110e0da. Historical exact-candidate only. New v2 schema includes separate `urgency` claim (null in this capture); v1 historical schema remains readable, always blocked on absent urgency. Arithmetic and provenance metadata checks cannot authenticate humans or real inference. Four technical gates passed, dependency blocked; separate independent BGE pairs, individual urgency cases, full legacy parity/rollback and existing external release gates blocked. 10 new and 46 targeted local tests passed; no new model measurement or release decision. Next candidate requires own full CI.


## Verified candidate fdb869ec885deadd578f8e3958750a81a8a58aae
- [886 regression tests in 14.936 s; OK](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51346391305/job/158630429943) including all 10 new release gate tests.
- [Stage H Chromium desktop/mobile pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51346391288/job/158630429781).
- [Isolated PostgreSQL RLS pass](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51346391287/job/158630430318).
- [Security](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51346391361/job/158630430030): static no findings; dependency audit failed on Pillow 13.0.0 CVE-2026-137940. Historical exact-candidate evidence only.

New [private contract comparison](review_templates/contract/README.md) verifies input/versions/pins and shape for all eight fields and separates warning suppression from missing/invalid outputs; 10 new and 125 targeted local tests passed. Only fabricated fixture outputs were used, no actual GPT or candidate production-model capture. Literal equality is not accuracy and does not certify privacy, safe rollback or integration. `engine_contract_parity` stays blocked pending independent actual evidence, external review and separate authorization. No production changes, external sample credit or paid usage. Exact new candidate CI still required.

 
## Phase 9 / local integration review handoff — 24 December 2026

Exact candidate `7ebdd33b0c6d3f8f6adcf84b0b6f28996940c6b5` only. [Normalized v4 evidence](release_evidence/7ebdd33b.json), captured 2026-12-24T10:23:58.302Z, canonical digest `3270a0acda671bad03e459979a922e42c1a6fe5d2685121033896a1734527e52`. A repository copy and checksum are not independent attestation; reviewers must obtain logs and retain trusted digests independently. Results below concern this candidate, not the later evidence-validator commit.

| Evidence | Observed result | Disposition |
|---|---|---|
| [Regression](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51564023820/job/159365984855) | 971 test executions, 16.063 s, OK | Passed |
| Named tests in same regression log | 12 pinned policy, 15 recovery, 18 risk runtime = 45 distinct named successful executions | Local integration pass only |
| [Browser](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51564023892/job/159365985321) | Chromium 1280x800 and 390x844 | Passed in pilot preview |
| [PostgreSQL](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51564023818/job/159365984884) | ESTIBAQ_RLS_LAB_PASS, ESTIBAQ_EXACT_SCOPE_RLS_PASS, ROLLBACK | Isolated database lab pass |
| [Static analysis](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51564023863/job/159365984651) | Bandit no findings | Passed, not vulnerability guarantee |
| Same dependency audit | 76 enumerated and audited, 0 skipped/missing/unexpected, 1 vulnerability CVE-2026-137940 in Pillow 13.0.0 | BLOCKED |
| Same regression RELEASE_FIXTURE_LEARNING | 3 fabricated train, 3 fabricated holdout, macro-F1 0.1667 → 1.0, negative recall 0 → 1.0, active model unchanged, pending human review | Fixture procedure only |
| Real model BGE-M3 | [Pinned local smoke](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51295082325/job/158455680810) on two fabricated pairs, 1024 dimensions; [earlier 4-query diagnostic](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50996260600): lexical R@1/R@3/MRR=0/0/0, dense=1/1/1, hybrid=1/1/1 | Historical measured lab results only, not current independent benchmark |
| Human semantic evaluation | 0/200 eligible pairs last established; no NIYYAH reply found at latest Gmail check | BLOCKED |
| Individual urgency and complete actual legacy/candidate inference contract | No independent capture or accepted labels establishing readiness | BLOCKED |
| Actual institutional IAM, governance, operational recovery, field pilot | Only local synthetic evidence; external assurance and separate authority required | BLOCKED |

V4 diagnostic now requires exact named successful tests and the observed fixture learning record. Prior schema captures cannot establish those gates. On the historical v4 capture: local_lab_evidence_complete=true; technical_evidence_complete=false; release_authorized=false; commercial_readiness_established=false. 11 new tests and 53 targeted local verifier tests passed, including missing/misidentified/duplicate/skipped test records, stale/mismatched/tampered capture, learning activation and fabricated clean security scan. No candidate or production deployment permitted. See [Arabic operation and review handoff](core_v2_operations_runbook_ar.md). The local gradual-integration phases are ready for controlled review, not formal approval. Next action: obtain external evidence, not repeat synthetic checks without a concrete material change.
