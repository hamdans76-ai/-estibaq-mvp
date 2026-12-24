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

## Stage G companion research: contextual Saudi complaints
Research-only LUB V2, publisher CSV CC BY 4.0, pinned revision 7aed5acc46227200dac1765cde5f9026c34a2ff6. Evaluate both source-version holdout directions after normalized and near-overlap exclusions; compare text-only, context-only and combined features with lexical and frozen BGE-M3. No actual-risk prediction or approval; synthetic labels do not count as independently human-reviewed pairs. See the LUB research workflow for execution evidence.

LUB baseline evidence: core_v2_lub_context_report.md. Investigate sarcasm minority imbalance with fixed balanced SVC and 5-fold training-only margin selection; both already observed source holdouts are diagnostic, not new independent evaluations. No change to alarm/risk decisions or user data.

Completed LUB sarcasm follow-up: core_v2_lub_sarcasm_report.md. Class weighting/margin adjustment improves sensitivity in some splits but adds false positives and lacks generalization; no automatic sarcasm classification or escalation.

## Stage G continuation: exposure-adjusted period comparison
Add a descriptive comparison of adjacent equally long completed periods within one tenant/service/channel. Unknown exposure or zero transactions blocks rates; count/rate direction differences are explicit, not risk alerts. Synthetic volume reversal illustrates why counts alone cannot establish worsening quality. Preserve ESQI weights, historical alert thresholds, independent-review/security gates and production unchanged.

## Stage G continuation: evidence-linked review screen
Use two completed UTC weeks in one authorized synthetic tenant/service/channel, reconcile accepted metadata rows with daily complaint counts, and require adequate transaction exposure, absolute and relative rate growth, multiple days and distributed author tokens before a review-only candidate. Fixed lab heuristics, not calibrated probabilities. No semantics/urgency claims or automatic notification, no production risk changes. See Stage 7 report for evidence.


## Stage G continuation: review-case lifecycle
Open a synthetic scoped case only from the evidence-linked review result, record acknowledgement/assignment/implementation, verify a completed seven-day post-action period, and permit separate explicit closure only after an observed decrease. Retain blocked and non-decreasing cases; do not infer causality or perform external actions. Reuse the in-memory HMAC chain with caller-held trusted checkpoint; caller authentication and durable evidence storage are not provided. See Stage 7 report for verified results.


## Stage G continuation: repeated corrective cycles
Permit a distinct revision/action reference only after verified needs_followup. Reuse scoped HMAC checkpoint and daily reconciliation. Compare each non-overlapping completed post-implementation week against the previous measured week AND original detection baseline; keep a partial recovery above baseline open. Separate implementers, verifiers and closure reviewers across all cycles. Bound the laboratory case at five cycles; no automatic external action, closure, or operational policy claim. Preserve per-cycle aggregate evidence and an explicit latest measurement cycle.


## Stage G continuation: persistent case ledger
Use local SQLite, existing CaseTimeline and AuditChain, exact tenant/service/channel/case primary key, caller-authenticated roles, externally trusted checkpoint and key, transactional verify/append with stale-writer rejection. Test restart including a separate process, concurrent updates, rollback, cross-scope access and stored-event tampering. Persist signed aggregate events, not raw complaints; reference contents and external checkpoint durability remain external responsibilities. Bound at 1000 lab events per case. UI uses temporary fabricated DB only; no production or paid storage.


## Stage G continuation: explicit prepared-event recovery and evidence binding
Add opt-in prepare/recover protocol to CaseStore: sign the exact authorized single event and require a caller-retained trusted pending ticket before attempt; recovery role, same scope and base head, transactional apply or confirm exact already-committed head, fail closed on divergence. Do not auto-adopt DB head. Test child exit after commit. Bind a canonical SHA-256 digest of accepted scoped review metadata, daily counts and reference strings to detected/measured events. Digest does not establish authenticity of external sources or raw text. Existing direct apply remains unchanged in purpose; no production authentication or durable independent journal provisioning.


## Stage G continuation: source and evidence provenance gate
Add scoped in-memory HMAC provenance ledger with explicit registration, independent origin attestation, digest-bound claim/manifest/label review, contradiction/insufficient and revocation/withdrawal. Source class alone establishes no trust. Additional opt-in weekly manifest gate requires exact current review digest and active source with explicit corroboration attestation; result remains review-only, not automatic alert. Separate learning artifact gate requires exact bytes and rights reference before further independent label review only, never training/holdout approval. Caller authentication, external truth/rights verification and durable registry remain external. No real sources or human reviews simulated as factual.


## Stage G continuation: persistent provenance links and impact queue
Persist source events with exact scoped registry identity and externally trusted HMAC head in same local SQLite file as cases (separate keys). Linked open/measure/close checks current source and case chains within same writer transaction; bind reviewed weekly digest and exact receipt/head to detected/measured events. Reject revoked/withdrawn, stale, mismatched or time-inconsistent evidence and block legacy direct measure/close for linked cases. Read-only impact queue checks supplied trusted case inventory, including historically closed cases, with no automatic reopen or action. Caller must supply complete inventory and secure heads; no linked prepared recovery or real identity/production integration yet.


## Stage G continuation: evidence re-review without historical rewrite
An explicit scoped case evidence reviewer (also analyst; distinct from lifecycle and source/evidence actors) may replace a revoked/withdrawn receipt with a current corroborated receipt from a different source ID. Recompute the original period and verify the exact replacement digest in the same SQLite transaction. Restore the effective evidence link only for identical projection, counts and screening decision; append a signed re-review event and retain original history. Changed projection records a signed new-assessment requirement, retains the impact queue and does not rewrite historical rates or close/reopen automatically. Distinct IDs and laboratory attestations do not establish independent real-world source truth. No production or paid service.


## Stage G continuation: separately approved corrected assessment
When a changed replacement projection has a signed evidence_revision_required event, require a distinct case_correction_reviewer plus analyst, exact current case/registry heads and original period recomputation for a second signed approval. Match the revision digest, records, exposure and qualification; reject superseded/duplicate/stale/revoked evidence and conflicts of reviewer identity. Project separate current correction status in the impact queue, keep the historical evidence issue and case state/rates unchanged, block linked measurement/closure until the original evidence is valid. Correction approval is not a transition, actual human review, new case, operational alert or proof of causation. A corrected follow-up is compared with historical baseline/previous measurements only, not a reconstructed performance history. New-case disposition remains explicit future work. No production changes or paid services.


## Stage G continuation: explicit corrected detection disposition
For an approved corrected *detection* only, require a distinct case_disposition_reviewer and analyst, current trusted case/registry heads, current correction receipt and recompute exact original period. Reject historical cases with implemented/measured/closed events pending separate policy. Qualifying correction requires a distinct new case ID; non-qualifying correction cannot create a successor. Freeze original case transitions (including direct, linked and prepared paths) and retain original state/rate. Atomically append signed disposition to parent and linked detected event to empty successor, with parent approval checkpoint and successor opening checkpoint. Verify lineage when both trusted heads are supplied to impact; never infer complete inventory. Later revocation flags disposition and successor, no automatic re-open/new case or action; separate explicit reconsideration policy and multi-head crash recovery remain pending. No production or paid service.


## Stage G continuation: prepared multi-head disposition recovery
Add opt-in prepare_disposition and recover_disposition without changing direct disposition semantics. Full original authorization/calculation and trusted heads at preparation, no database writes; domain-separated HMAC ticket binds exact parent/optional successor entry, base/next heads, relationship, registry ID/checkpoint and scope/taxonomy. Caller durably retains ticket and trusted base externally. Recovery requires case_recovery plus analyst; one writer transaction applies both exact entries or confirms both exact committed entries, including reopening after process exit. First application requires exact prepared current registry head; changed source head blocks application. After confirmed commit, permit trusted descendant registry head and report current evidence validity separately. Partial/truncated, advanced, tampered, competing or cross-scope histories fail closed; no automatic adoption of database heads or automatic external action. Ticket expiration/revocation, independently secured journal and external durable checkpoint handoff, broader historical action/reconsideration policies and real identity verification remain outside lab.


## Stage 6 companion diagnostic: public Arabic STS (not complaint holdout)
Use publisher-declared Apache-2.0 SILMA Arabic-Arabic STS split at fixed revision and published SHA256; no raw texts committed, no training. Deterministic fixed 50 per score bin (250 pairs), exclude normalized duplicate/reversed/conflicting pairs, normalized identities, known local corpus text and inline prior BGE examples, and repeated text within selected sample. Compare fixed token Jaccard, frozen BGE-M3 cosine and fixed 50/50 Jaccard/nonnegative-cosine score fusion using Pearson/Spearman and predeclared 0.8 similarity thresholds. This is general sentence similarity, not ranked retrieval RRF, Saudi complaint issue labels, or proof of no model-pretraining overlap. Publisher human-score claim not independently verified for Arabic pairs. Results do not count toward the 200 independently reviewed Saudi operational-issue pairs; no automatic decision, real complaint ingestion, production or paid service.


## Stage 6 companion: dev-only threshold calibration and separated external test
Reconstruct and verify prior 250-pair manifest; exclude those texts and named local corpus texts, then choose 250 development and 250 new evaluation pairs, each 50 per fixed label bin. Exclude normalized exact and character trigram Jaccard >=0.85 overlap between prior/dev/test; no proof of semantic/pretraining disjointness or real event-group independence. Freeze BGE bytes/revision. Before scoring evaluation, choose dev-only threshold by maximum F1 (ties higher precision and higher threshold) on 0.40–0.96 grid step .02; compare hybrid dense weights .25/.50/.75 with same grid, and a conservative dense threshold requiring dev precision >=.70 if feasible. Preserve fixed 0.80 baselines in new evaluation; no test re-fitting. No production threshold approval, model weight training, new Saudi complaint pairs, paid inference or raw sentence export.

## Stage 6 continuation: independent sample intake readiness
Add a private lexical overlap screen at fixed character-trigram Jaccard >=.85 across candidate case boundaries and all supplied exclusion partitions. Keep within-pair paraphrases eligible, block flagged batches in the CSV intake before blind review, and report only aggregate counts on stdout; private findings include opaque IDs only. Exact/group gates remain. It does not prove semantic or event independence, provenance, reviewer identity, or exclusion completeness. Add progress-only partial review validation without gold distribution, model output, or self-certification. Existing finalization still requires two complete reviews and explicit adjudication. Provide Arabic handoff with suggested 20-pair process pilot separate from the final candidate pool. No real records, no simulated human certification, no production or paid calls.

## Stage 6 continuation: verified offline review evaluation
Connect finalized CSV gold to locally verified BGE-M3 weights (exact published checksum and byte count, independently pinned six-file snapshot digest). Require disjoint private model/review directories, no non-loopback Linux interfaces, no remote code/weights pickle/download, CPU batching and output dimension 1024. Scope/gold/composition/evaluator checks before encoder invocation. Explicit procedure-pilot flag only for smaller samples; no certification. Compare token Jaccard, dense cosine and fixed 50/50 score fusion at the previously declared .80 threshold as well as V2/V3 review policies; uncertain cases remain out of definite-class confusion matrices. No reranking accuracy assertion or threshold tuning. Test actual model integration on two fabricated cases in a network namespace, not a new complaint benchmark; full security/privacy and reviewer identity remain external.


## Parallel development and deferred acceptance (2026-12-23)
Continue independent work on the development branch while Stage 6 acceptance remains blocked by the independent 200-pair Saudi complaint evaluation and an officially patched Pillow dependency. Keep the two gates open and return to each when evidence becomes available. Never treat downstream lab implementation as approval of an upstream model or dependency. Preserve all prior results and avoid repeated diagnostics unless a material change warrants re-testing.

- G: complete remaining coverage/ESQI, dashboard/mobile, government and retail scenario gaps only after reviewing existing implementations and evidence.
- H (documented continuity roadmap): prepare an authorized one-service pilot, proposing four weeks of denominator collection and a comparable observation period, plus sample size, response rate, bias and uncertainty evaluation, institutional authorization/isolation, security and operational assessment. Build and test only isolated synthetic pilot tooling for now; actual collection, real customer data, live integration and a commercial readiness decision require separate authorization and evidence.
- Proposed final workstream (provisional Stage 9, not a previously verified numbered roadmap item): release-candidate evidence matrix, reproducible isolated end-to-end, mobile, authorization and tenant isolation tests, migration/rollback and incident-recovery rehearsal, deployment checklist and outstanding-gate register. No release, publication, production change, main merge or paid service. Do not label this workstream formally approved or claim actual operational readiness. If another authoritative roadmap defines Stage 9, reconcile before implementation.
- Completion: preserve exact test artifacts and commit-linked results, separate synthetic tests and independent human evidence; final accreditation stays pending until both Stage 6 gates and all applicable release gates pass and the user makes a separate release decision.


## Stage H continuation: synthetic pilot measurement (2026-12-23)
Implement a one-service two-adjacent-28-day protocol with predeclared transaction-level aggregate strata, reconciled daily invitation/response/CSAT and transaction/exposure counts, missing/duplicate data gates, response gaps, conditional Wilson intervals, nonresponse identification bounds and baseline eligible-mix standardization. Reuse G coverage and exposure functions; synthetic and exact tenant/service/channel only. No field data, external authentication, causal or representative sample claim, or approval. See core_v2_stage8_report.md for targeted local verification and limitations.


## Stage H continuation: standalone synthetic pilot UI
Add isolated Arabic Streamlit preview for two fabricated sector scopes and seven data/authorization states, consume the existing pilot measurement, show availability, uncertainty and composition diagnostics, and keep a non-interactive field gate checklist. Add local pure/contract tests, actual Streamlit AppTest and Chromium desktop/mobile checks to the existing branch CI. No uploads, production, real auth or deployment; actual consent and authorization are external. See core_v2_stage8_report.md.


## Stage H continuation: scoped pilot access and privacy boundary
Reuse membership resolver and evaluate_pilot through explicit trusted registry and one current purpose-bound grant; bind exact immutable plan fields and revision, reject disabled/mismatched/expired/revoked/ambiguous authorization before reading the scoped aggregate provider, fail closed on foreign/non-synthetic/oversized/out-of-period provider data. Audit pseudonymous attempt/authorization/outcome without raw identifiers or payload. Fail delivery on audit failure. Connect standalone synthetic preview to the lab boundary with fictional records and ephemeral key; no real auth, credentials, storage, external consent or production. See core_v2_stage8_report.md.


## Stage H continuation: durable synthetic pilot journal
Add a local bounded SQLite store for trusted fictional registry/membership/grant snapshots and pseudonymous access events using existing AuditChain, domain-separated store keys, external trusted checkpoint, writer-transaction serialization of revocation and authorized aggregate read, fail-closed stale/tamper/truncation/wrong-key detection and actual subprocess interruption tests. Config and access journal are synthetic only; audit attempts roll back on precommit crash, lost postcommit external head remains blocked. No real credential system, production, field data or automatic checkpoint adoption. See core_v2_stage8_report.md.


## Stage H continuation: recoverable external checkpoint handoff
Add optional signed exact base/next intent retained by trusted sink before SQLite commit; local fsynced non-clobber pending file and independently initialized trusted head, exact committed/not-committed recovery without provider replay or result redelivery, durable checkpoint before cleanup, fail closed on divergence, corruption, missing head or wrong key/store. Test actual subprocess exits on both sides of commit. Prototype only; protected external store and production operator/auth remain outside scope. Begin provisional Stage 9 evidence register while accreditation gates remain open.


## Provisional Stage 9 continuation: offline release-evidence gate
Implement structural verification of authenticated latest-attempt GitHub capture by independently retained digest, exact candidate/repo/branch/job/steps/log markers and proposed 24-hour freshness; separate static from dependency gate, require same-candidate RLS, refuse incomplete/failed/mismatched input. Preserve independently verified historical 723-test candidate capture; no reuse on new commits. Check holdout metadata only, always block external human provenance/acceptance and production authentication/operations/pilot/governance/user approval. Add readiness validator path trigger to existing branch-only RLS lab. No deployment or release authorization. See core_v2_stage9_readiness.md.


## Provisional Stage 9 continuation: isolated backup, restore and rollback rehearsal
Use SQLite online backup of verified dedicated synthetic journal, signed manifest and independently pinned exact latest head, exclusive new restoration, schema/byte/chain integrity verification and stale/foreign/corrupt bundle denial. Actual isolated compatible index migration with transactional injected failure and subprocess crash rollback; safe rollback to separate verified clone before new writes, reject older trusted head after advancement. Measure two tiny synthetic load drills and document operator runbook; no production RPO/RTO, live database, auto-failover or release. Trigger existing isolated RLS on restore module/test changes for exact-candidate evidence.


## Provisional Stage 9: integrated verification and gated closure
Preserve exact 90f94c38 candidate capture (763 regression, browser, isolated RLS and static pass; dependency audit failed). Align readiness validator RLS setup requirement with actual PostgreSQL container initialization, not nonexistent Python. Add cross-module synthetic integration tests for intake, NLP, scoped lexical/hybrid retrieval boundary, risk/agent advisory, ESQI/pilot same-snapshot consistency, backup/restore and revocation, no auto-activation with archived actual tiny fixture training and overlap/unreviewed rejection. No new BGE accuracy result or independent review. After exact implementing candidate CI completes, no repeated synthetic work absent a material defect or new evidence; continue independent holdout/Pillow monitoring and keep external production, real pilot and authorization gates blocked. See core_v2_stage9_readiness.md.


## Independent parallel work: opt-in text-driven risk review (2026-12-23)
Close the identified upstream-label dependency in an isolated opt-in path, with exact tenant/service/channel scope, rule-only negative sentiment plus unambiguous dialect-v3 defect hint, no reliance on claimed sentiment/category/urgency/verification, and aggregate-only human-review candidates. Reuse the 24-hour pattern rule and optionally the existing two-week reconciled exposure review; abstentions stay in the ledger. Legacy structured path remains unchanged. 15 new tests plus 29 earlier targeted tests pass locally; single-process repeated short-text latency measured at 100/1,000/10,000 rows, not production load. See core_v2_text_risk_report.md. Keep independent sample, dependency, field/IAM and release gates open.


## Independent parallel work: model monitoring and guarded learning (2026-12-23)
Implement opt-in exact scoped, version/digest-bound, adjacent seven-day UTC synthetic cohort evaluation with independent reference pin, reviewed-label completeness, class minimums, no ID/group/normalized-text overlap, abstentions as errors for F1/recall, separate distribution/coverage, proposed absolute quality floors and deterioration triggers. Explicit guarded reviewed training recomputes monitor gate, requires analyst plus reviewer, verifies scoped partitions and excludes all monitoring observations from train/holdout. Existing candidate registry remains human-governed; legacy API and production unchanged. 17 new tests and 71 targeted local executions passed; actual tiny candidate archive stays pending and active unchanged. No new independent pairs or actual model quality claims. See core_v2_model_monitor_report.md.

## User-requested integration reminders
Before formal review, compare core_text_risk and legacy structured paths with exact candidate evidence and rollback plan. During review, document findings and explicitly ask for the integration/replacement decision; after documented review, remind about the conditional decision and candidate retest. Existing hourly follow-up records these three reminders. No automatic merge, engine replacement, production change or paid activation; all prior gates and separate approval remain required.


## Independent parallel work: concurrent multi-tenant lab load (2026-12-23)
Run actual in-process concurrent pipeline (membership, NLP, text risk, quality, isolated mock semantic retrieval and pseudonymous audit) on a fixed 16-tenant deliberately mixed synthetic corpus and distinct per-scope expected outputs. Bounded workload, check denied inputs unread and all audit associations; 12 measured repetitions, 1,536 requests including 768 expected denials, zero unexpected outcomes. Measure queue-inclusive and service p95 separately. Actual SQLite shared-head contention shows only one completion and stale-head denials before provider reads; per-tenant temporary journal drill verifies all 16 isolated journals independently without introducing deployed routing/coordinator. 6 new tests, 77 targeted local executions. See core_v2_multitenant_report.md and release_evidence/multitenant_load_2026-12-23.json. Next: trusted scoped admission/checkpoint coordination with bounded backpressure, no implicit head adoption or production capacity claim. Preserve all external acceptance gates and merge reminders.


## Independent parallel work: bounded scoped pilot coordinator (2026-12-23)

Address actual shared-head contention without bypassing stale-checkpoint verification. Opt-in Linux coordinator uses server-owned exact scope/provider, distinct journal/head paths, process-local bounded global and per-route admission, bounded local writer wait and cross-process nonblocking flock. Recheck trusted clock after waiting; serialize run/config/explicit recovery; signed pending intent and durable exact checkpoint settlement before delivery. Reject overload without provider read; never retry/replay or adopt arbitrary heads. Three 64-operation synthetic batches on 16 scope journals: 144 successful, 48 expected foreign denials, 576 verified events, zero unexpected outcomes. 12 new and 78 total targeted executions passed; see core_v2_coordinator_report.md. No distributed serving, actual IAM/field data, real BGE quality or production decision. Scoped legacy mixed-corpus feed/exclusion side channel and protected operational services remain unresolved. Preserve external gates and integration reminders.


## Independent parallel work: scope-bound complaint and knowledge feeds (2026-12-23)

Close demonstrated mixed-corpus exclusion-count leak and unscoped same-tenant sibling inputs in an isolated opt-in adapter, not by changing legacy engine. Require current membership plus explicit exact tenant/service/channel grant, reject before reads; strict typed bounded scoped provider, parameterized read-only SQLite filtering exact scope/test/knowledge roles before materialization and lexical/hybrid encoder, validated snapshot/ledger from trusted typed provider. Remove exclusion counts from opt-in result only, preserve within-scope conflict and duplicate counts. Both structured and text review retain their distinct semantics. 16 new and 43 targeted local tests pass, 16-scope actual SQLite two-world 128-request matrix yields 64 exact full-result and audit matches, 32 mock encoder input matches after 10,081 unrelated complaints and 32 unrelated/restricted docs; zero differences. See core_v2_scoped_pipeline_report.md. Timing, real IAM/RLS integration and trusted data labelling remain unverified. No direct legacy/production changes; all accreditation gates and engine reminders remain.


## Independent parallel work: engine transition review and rollback-view rehearsal (2026-12-23)

Verified main app code at f04baefec3853bc1c00f9bada1516f1b23bdaca0: per-feedback GPT-4o-mini output, four sentiment labels, urgency 1–10, department/cause/action/PR draft, legacy early_warning predicate and WhatsApp attempt. This contract is not equivalent to the lab structured 24-hour grouped pattern nor the text-only group review. No paid/production call and no assertion deployed head equals main. Add exact-scope single-read paired lab comparison of canonical grouped 24-hour signals, isolate unmapped legacy labels, retain blocked text as not comparable, no automatic choice. Pure before/parallel/text/rollback view rehearsal (8/8 identical restored views; 8 reads, 24 audit events across 8 fabricated scenarios; 11 new and 54 targeted tests). See core_v2_engine_transition_ar.md for comparison, actual functional gaps, proposed before/during/after gates and rollback sequence; actual serving transition/rollback is not tested or authorized. Preserve all external gates and integration reminders; separate independent high-urgency case/contract evidence is needed beyond semantic-pair assessment before replacing per-feedback functionality.


## User-approved gradual integration, independent opt-in phase 1 (2026-12-23)

User agreed to gradual engine integration, then completing remaining work; prior no production/main/paid restrictions remain. Implement core_gradual_integration.parallel_review on one exact scoped authorized synthetic snapshot; legacy normalized per-feedback fixture contract bound to source scope/ID/digest, copied validated rows, preserve warning predicate and original normalized fields, no GPT/provider paid call. Distinct individual text severity cues and two grouped review policies, never suppress a known legacy warning because no pattern exists; missing legacy explicitly unknown, mismatched/conflicting snapshot fails closed; no automatic alerts/replacement. 15 new/69 targeted tests, all 40 normalized warning threshold combinations, 9 synthetic cases 13 rows, preserved 3/3 known warning flags, 1 explicit missing output, 3 unverified individual text urgent cues and 1 separate group candidate. See core_v2_gradual_integration_ar.md. Independent field/high-urgency evidence still required as well as Stage 6 200-pair gate. Pillow advisory names 13.1.0, official release not verified (GitHub release tag lookup 404); preserve lock and unsuppressed audit. Continue reminders and no extra synthetic cycles absent a concrete engineering gap.


## Gradual integration phase 2: independent individual urgency evaluation protocol (2026-12-23)

Implement a distinct private offline workflow for human-authored synthetic individual cases, independent of the semantic 200-pair holdout. Proposed 200 cases (80 urgent, 80 routine, 40 uncertain, with four domain minimums); two blind reviewers, separate adjudicator, steward and model authors, declared prior/train/dev exclusions and 85% lexical-trigram screen; immutable digest pins, separately frozen normalized legacy captures and text safety cues, separate missing/uncertain counts, aggregate three-arm metrics and proposed fixed Wilson/recall/extra-warning floors. Private POSIX CSV adapter and header-only templates in review_templates/urgency; no actual humans or paid inference, no claim that digest proves provenance, no production authorization. 13 new software tests and 82 total targeted local tests passed. Zero eligible independent urgency cases received; semantic pair gate unchanged. Exact-candidate CI to verify after push.


## Phase 9 corrective CI-only work: functional preview timeout (2026-12-23)

Candidate 86bfe7066fc23bfa738b88d45a7634ee933bd837 executed 876 regression tests on GitHub: all 13 new individual urgency tests passed, but one existing Streamlit preview case (test_multi_disposition_recovery_preview) errored on the default 3-second AppTest script timeout. No assertion failure; intermittent CI delay is suspected, not proven. Explicit 10-second per-script bound for all 14 tests of that functional preview class, unchanged assertions and no retry/suppression. This is not a production latency target. Trigger isolated RLS on this test file for exact-candidate evidence. No app, main, production or dependency changes. Verify complete workflow on new candidate; remain blocked on security and independent sample.


## Phase 9: explicit urgency and functional parity release evidence gates (2026-12-23)

Captured actual exact previous candidate cdba2d7537ba7842d1ec5ccf33f1734833d5cc9e GitHub metadata and log summaries: 876 tests OK, desktop/mobile Stage H pass, isolated RLS pass, static no findings, dependency audit still reports Pillow CVE-2026-137940. Preserve historical capture at release_evidence/cdba2d75.json with independent digest; cannot reuse to certify later candidates. Backward-compatible v1 capture plus strict v2 explicit independent urgency claim, separate from semantic pairs; validates provenance/case/gold/prediction/aggregate pin shape and aggregate digest, exact version binding, distinct artifact pins, per-domain counts, metric arithmetic, comparison and proposed floors, rejects fixture/mock/metadata reuse. Even structurally good results remain blocked on authenticated human/capture verification, and full actual legacy contract parity/rollback remains an explicit external gate. 10 new and 46 targeted local tests passed; no new real-human evidence or production/paid activity. Existing release decision remains blocked.


## Gradual integration phase 3: private full individual contract comparison (2026-12-23)

Concrete open gap: the prior per-record review checked warnings and exposed only four normalized legacy fields, while the main analyze_with_ai contract contains eight fields and includes source/location in its prompt. Add opt-in offline private comparison of the eight normalized fields on an existing frozen individual urgency cohort. Pin the source/location context and exact text/input digest, exact old/new commit, separate capture references and capture digests; require explicit missing entries, classify unsupported shape/field and distinguish lost versus unknown legacy warnings. Literal field equality does not measure semantic accuracy or human judgement. Conservative normalized shape (nonempty bounded texts, string/null PR draft) may reject outputs main accepts; counts unsupported instead of rewriting. Private CLI and empty contract templates, aggregate-only results, no actual model inference, real data, paid service, send or rollout. 10 new, 125 targeted local tests passed. Full actual contract, independent human quality and rollback are still blocked; the existing release gate remains closed. No new semantic-pair evidence. See review_templates/contract/README.md.


## Dependency audit coverage correction (2026-12-23)

The isolated official Pillow correction lab at commit b37eabd4049955c64537c5227c3746a5ab82a732 recorded 26/26 upstream tests (0.14s), 896/896 Estibaq tests (15.535s), and a successful pip check. The expanded first run exposed 15 reported findings in installer tools pip 24.0/setuptools 79.0.1; upgrading those to published pip 26.2/setuptools 84.1.0 removed the known findings among the 75 audited packages in the second run. That run still failed deliberately because Pillow 13.1.0.dev0 was skipped by the auditor (not a published stable PyPI version): https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51350328597/job/158644029738. Thus the source correction is compatible but not certified. Standard feature security audit now upgrades isolated installer tools, enumerates all installed packages (pip freeze alone omits tools), validates pip check, rejects skipped or missing or unexpected package/version entries and vulnerability/command failures without suppression. Published runtime requirements/lock and application unchanged. Standard security workflow must remain blocked on affected stable Pillow 13.0.0 until the official fixed stable version is available and exact candidate evidence passes. No change to independent human sample or real old/candidate parity and rollback gates. Continue watching official release and NIYYAH per existing follow-up; no daily synthetic reruns without new evidence.


## PostgreSQL exact-scope read-only RLS drill (2026-12-24)

Concrete gap in previous isolated PostgreSQL RLS lab: its policy covered tenant isolation only; exact service/channel filtering and current scope grants were tested in SQLite/Python but not actual PostgreSQL RLS. Extend the existing ephemeral PostgreSQL 16 SQL drill with additive, synthetic read-only complaint and knowledge tables. Require both tenant membership and an exact principal/tenant/service/channel grant (expiry and revocation checked at statement time), synthetic/test flag, and restricted-knowledge permission. Test cross-tenant, same-tenant service/channel, expired/revoked/missing grants, missing membership, restricted knowledge, non-test rows, direct unauthorized mutations and grant escalation, post-revocation reads and unaffected independent principal. SQL runs as distinct unprivileged roles selected by the lab superuser; rollback all setup. The separate exact-scope marker must be observed in the actual new candidate job before claiming success; existing tenant RLS tests retained. This is a database-layer lab, not actual application-to-IAM integration, production migration, or user identity certification. Existing external security and independent human gates remain blocked; no customer data or paid service.
