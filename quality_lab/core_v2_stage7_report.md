# Stage G / provisional Stage 7: coverage-led ESQI and sector preview — 2026-12-22

The earlier continuity document names this work as Stage G (coverage, operating denominators, dashboard, mobile, government/retail). A distinct nine-stage list beyond Stage 6 was not recovered. User asked to proceed, so development begins on the existing feature branch only; Stage 6 remains open pending independent 200-pair review and full security clearance. Do not interpret this step as closeout, release or deployment.

## Implemented
- `core_coverage_ledger.py`: scoped synthetic daily evidence, source references, fixed denominator definitions per metric, exclusive completed periods, exact date coverage and missing/partial day detection. Reject duplicate dates, live rows, unsupported definitions, impossible counts and missing evidence. Derive existing ESQI Snapshot from complete days instead of a manually asserted coverage boolean. Do not change existing ESQI weights or risk thresholds. Rate = accepted complaint records / same-scope transaction count * 1000 only when both denominators and complete coverage exist; not a percentage, unique incident count, verified correlation, or causality.
- `core_coverage_demo.py`: fabricated seven-day retail delivery and government appointment fixtures. Retail incomplete: 6/7, ESQI and rate unavailable. Retail complete: 7/7, ESQI 83.75, 8 complaint records per 1000 transactions (8/1000). Government complete: ESQI 87.9, 10 complaint records per 1000 (5/500). Prior retail ESQI 81.75, observation +2 points, on-time resolution +10 percentage points, not causal proof. These fixture results were computed locally, not client/field metrics.
- Existing isolated RTL core preview now derives coverage and indicators from the daily ledger; checkbox simulates actual missing/present fixture date rather than directly certifying coverage. Display two sector scenarios separately and unavailable values; preserve earlier UI/risk/learning behavior. Add actual browser checks for 6/7 -> 7/7 and rate at existing desktop/mobile viewports.
- 12 new pure Python local coverage tests passed. Added one integration UI test; awaits CI because Streamlit unavailable in local environment. No BGE rerun necessary for this coverage-only change.

## Gates
Evidence references and role assertions are synthetic metadata, not authenticated or verified external sources. Actual service transactions, coverage and complaint records must be supplied by an authorized organization in a separate environment; investigate data quality and privacy, database RLS, sample representativeness and security before field validation. No production changes, no paid services, no field trial or approval. Stage 6 independent sample remains zero.

## Verified run evidence from 640864a7
- [Regression 51027554033](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51027554033): 258 executions, 253 unique test names, zero failures, 1.624s. 12 coverage unit tests and the new UI integration test passed.
- [Browser 51027554097](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51027554097): actual Chromium checks passed on 1280x800 and 390x844, navigation and coverage simulation 6/7 -> 7/7, ESQI 83.75 and rate 8.0, no horizontal document overflow. No production browser tested.
- [Security 51027554131](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51027554131): static code scan no issues; dependency gate fails on Pillow 13.0.0 CVE-2026-137940. No suppression or paid services.
- Main remained f04baefec3853bc1c00f9bada1516f1b23bdaca0. Stage 6 independent reviewed data remain zero. Added Arabic collection guide and blank reviewer CSV headers for user to coordinate human review; not imported data or completed reviews.

## Research-informed requested resolution — follow-up / experimental
- Re-read official abstract of Alghamdi (UTA + SDL), Alrefae et al. article and Sa'7r ACL record. New traceability note `core_v2_research_application_ar.md` separates published findings, original implementation and missing evidence. UTA lists CC BY-NC-SA for dissertation; do not infer rights to the tweets. No original samples imported.
- Implement `core_resolution_review.py`: explicit customer-request indicator, context, negation/hearsay/multiple requests abstention, separate politeness/emphasis signals, and proposed role/metric for human review. Keep V3 issue hints, verified severity, risk, existing agents and quality metrics unchanged. No automatic assignment, execution or confirmed diagnosis. Original exploratory rules, not the authors' taxonomy.
- Eight request types: refund, replacement, technical repair, delivery status, delivery completion, support response, billing review and cancellation. Preserve no-request complaints; ambiguous refund inquiries abstain. Lab pipeline opt-in gates before evaluation, exact source-ID dedup and scope inherited; preview displays a synthetic requested delivery-status action and proposed operations reviewer. Browser check on desktop and mobile added.
- 13 targeted local unit/integration tests passed (10 request tests, 3 integration tests). No new BGE score claimed. Await actual CI; Stage 6 independent review zero; no production/paid calls.

## Verified run evidence from 0d4d7f7bcd2fb5a9ab194e3406df532146f3f3bf
- [Regression 51029226491](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51029226491): 271 test executions, 266 unique test identifiers, no failures, 2.438s. 13 additional research-informed request and integration tests compared with previous 258 executions.
- [Browser 51029226478](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51029226478): Chromium desktop 1280x800 and mobile 390x844 verified requested-resolution card and previous coverage scenario; both passed. Synthetic preview only.
- [Security 51029226501](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51029226501): Bandit medium/high severity findings 0, low severity findings 4 (B101 assert_used); pip-audit failed with one known vulnerability in Pillow 13.0.0 (CVE-2026-137940), no fix version reported by this run. No suppression. Security gate remains open.
- Independent human-reviewed 200-pair corpus: 0/200. No new external model accuracy, customer impact or field evaluation claimed. Stage 6 approval remains open. Stage G work remains experimental.

## Same-scope exposure-adjusted comparison — evidence from 7d9afb95855c428de1eaa070b864d5b1b6230302
Added core_exposure_compare.py and volume_scenario; same authorized synthetic tenant/service/channel, consecutive equal completed periods, identical exposure definition. Trust only summaries derived within the synthetic lab; roles are supplied by caller, not authenticated here. Incomplete coverage/exposure and zero transactions block trend output. Compare exact integer cross-products before rounding; zero prior complaints blocks relative percent, not absolute difference. Reject live rows/invalid/inconsistent denominators and cross-scope comparisons. No statistical significance or causality established; no existing risk threshold or auto-alert behavior changed.

Fabricated retail example: 12/1000 -> 8/1000, rate delta -4 per 1000 and relative -33.33%. Distinct fabricated volume reversal: 12 records/1000 transactions -> 16/2000, count +33.33% vs rate -33.33%, so raw count and rate directions disagree. The display explicitly separates both and marks unavailable when coverage incomplete. These are computed fixture values, not field measurements.

Verified actual CI:
- [Regression 51054572082](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51054572082/job/157634971360): 333 executions, 328 distinct, no failures, 2.683 s. 12 new unit tests and one UI integration test passed. Local 24 coverage + comparison unit tests passed.
- [Browser 51054571505](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51054571505/job/157634970645): Chromium 1280x800 and 390x844; new comparison, volume reversal, existing navigation, prior coverage and no horizontal overflow passed.
- [Security 51054571464](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51054571464/job/157634970309): Bandit 0 low/medium/high; dependency audit failed one known Pillow 13.0.0 CVE-2026-137940; no bypass.
- [LUB sarcasm diagnostic](core_v2_lub_sarcasm_report.md) completed; no model approved for auto-escalation. Independent reviewed pairs 0/200. No production/paid services.

## Evidence-linked escalation review screen — verified 135b2d071e9afe0e10f92a122440db54714b1680
Implemented core_alert_review.py/core_alert_demo.py and isolated preview. Two adjacent completed UTC weeks in one tenant/service/channel; no cross-channel aggregate. Scope checked before consuming records. Full ledger and transaction exposure, minimum 100 transactions each period; reconcile accepted scoped complaint metadata against every daily ledger count. Reject conflicts on projected complaint metadata, invalid IDs/categories/UTC dates, disregard foreign scope/live rows, exact duplicate metadata counted once. Unknown category explicitly None and counts toward reconciliation; unknown author token disqualifies that category's review candidate. No raw text, author tokens, or source IDs in output, no reliance on unverified urgency/sentiment.

Fixed experimental heuristic: >=5 current records, >=2 records/1000 absolute growth, >=2x earlier rate or nonzero when prior count zero, >=2 active days, >=3 distinct author tokens, no missing tokens, no token majority (>50%). These are design choices, not trained or field-validated thresholds. Tokens are not verified people and category records are not unique incidents; test cases do not establish predictive performance. Does not suppress other safety/incident review, send notifications or alter production/historical risk. Candidate only, auto_alert and auto_escalation false.

| Fabricated case | Prior/current transactions | Prior/current records | Rate per 1000 prior/current | Current active days/tokens | Outcome |
|---|---|---|---|---|---|
| Distributed growth | 700 / 700 | 2 / 8 | 2.86 / 11.43 | 4 / 8 | Review candidate |
| Volume increase | 700 / 4200 | 2 / 8 | 2.86 / 1.90 | 4 / 8 | Not candidate |
| Single token | 700 / 700 | 2 / 8 | 2.86 / 11.43 | 4 / 1 | Not candidate |
| Single day | 700 / 700 | 2 / 8 | 2.86 / 11.43 | 1 / 8 | Not candidate |
| Incomplete coverage | unavailable | unavailable | unavailable | unavailable | Blocked (6/7 current days) |

Actual verification:
- Local 19 new unit tests passed. [Regression 51062540097](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51062540097/job/157662285269): 353 executions, 348 distinct, all passed, 4.025 s. 19 units + 1 integration UI test added.
- [Browser 51062540121](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51062540121/job/157662285731) passed on Chromium 1280x800 and 390x844, new screening and prior checks.
- [Security 51062540093](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51062540093/job/157662285741) Bandit 0 low/medium/high; dependency audit remains failed on Pillow 13.0.0 CVE-2026-137940. Main unchanged f04baefec3853bc1c00f9bada1516f1b23bdaca0. Independent human-reviewed pairs 0/200. No paid services or production changes. No Stage 6/7 approval.


## Evidence-linked case lifecycle — verified cad47cb566dc70816e3679ee8ae677ce5a4af95b
Added core_case_timeline.py, core_case_demo.py, 24 unit tests and one UI integration test. Only open a synthetic case when the actual evidence-linked screen returns the specified category as a review candidate. The case is scoped to one tenant/service/channel/category with explicit taxonomy, not a cross-scope incident. The original detection-week category count and transactions are retained. The existing complete daily reconciliation gate is reused for the post-implementation week; the preceding seven days also need valid evidence. Compare exact integer cross-products, not rounded rates. Post period starts on the first complete UTC day after implementation and ends seven days later. The fabricated overlapping prior days retain the screening records in the demonstration. A blocked measurement leaves the case implemented and can be retried; an unchanged or rising rate yields needs_followup and cannot close. The lab does not yet model repeated corrective-action cycles.

Authorization is supplied by caller: analyst opens/acknowledges/assigns, assigned case_owner records implementation, separate analyst+case_verifier measures, distinct case_reviewer (neither owner nor verifier) explicitly closes only a measured case with observed decrease. Require evidence references and chronological aware timestamps. Reuse in-memory HMAC chain; stale checkpoints, tampering and truncation against caller-supplied trusted checkpoint are rejected. No production authentication, durable checkpoint/evidence store or validation of submitted reference contents provided here; no actual human review, customer data, action, notification or causality proof. Fixed seven days and descriptive decrease-only closure are lab design choices, not calibrated policy. Summary excludes actor tokens and raw complaint data.

| Fabricated scenario | Detection week | Follow-up week | Rate per 1000 | State |
|---|---|---|---|---|
| Decrease | 8 / 700 | 2 / 700 | 11.43 to 2.86 (delta -8.57) | reviewed_closed via simulated explicit review |
| Increase | 8 / 700 | 10 / 700 | 11.43 to 14.29 | needs_followup |
| Unchanged | 8 / 700 | 8 / 700 | 11.43 to 11.43 | needs_followup |
| Incomplete follow-up | 8 / 700 | unavailable | unavailable | implemented, no closure |
| Incomplete screening | unavailable | unavailable | unavailable | screening_blocked, no case |

Simulated elapsed times: detect-to-acknowledge 2 h, assign-to-implement 24 h, detect-to-reviewed-close 218 h; 75% decrease in the fabricated equal-exposure example. No field KPI asserted.

Verified actual evidence:
- Local 24/24 new unit tests passed, 0.013 s.
- [Regression 51066562758](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51066562758/job/157676087598): 378 test executions, 373 distinct identifiers, all passed, 4.386 s (25 added executions, including the new UI integration).
- [Browser 51066562836](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51066562836/job/157676079816): Chromium desktop 1280x800 and mobile 390x844 both passed new lifecycle assertions, prior screen/comparison/coverage checks and no horizontal overflow.
- [Security 51066562800](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51066562800/job/157676081712): Bandit no findings low/medium/high; dependency audit failed Pillow 13.0.0 CVE-2026-137940, no suppression. [Latest stable release](https://github.com/python-pillow/Pillow/releases/tag/13.0.0) checked 2026-12-22. Main unchanged f04baefec3853bc1c00f9bada1516f1b23bdaca0.
- Independent human-reviewed pair dataset remains 0/200; no new BGE accuracy claim, Stage 6/7 approval, production change or paid activation.


## Repeated corrective cycles — verified 19e283f233d05f4cea167cf58a4fa134a01ab585
Extended CaseTimeline rather than adding a parallel lifecycle. Only an authenticated caller-supplied analyst role may explicitly reassign after a verified needs_followup; distinct action reference and revision reason reference required, and each implementation reference is unique within the case. A separate next seven-day completed UTC post-implementation window is required; the previous cycle's observed measurement is retained. Reuse original evidence-linked scope, daily reconciliation, transaction minimum, caller-held HMAC checkpoint and chronological event log. Compare exact cross-products to the most recent measured period and original detection week; closure eligibility requires both rates to decrease, not merely a partial recovery above or equal to original baseline. A separate explicit reviewer still must close. Earlier implementers may not verify later cycles, earlier verifiers may not become implementers, and no past implementer/verifier may close. Missing follow-up evidence retains implemented state, can be retried within the same cycle and does not count as a completed new measurement. Explicit latest_measurement_cycle indicates whether a summary's last verified rate is from an earlier cycle; per-cycle aggregates retain completed counts, exposure and step/original delta. No actor or raw complaint content in public summary. No automatic action, notification, learning or production change.

Five cycles is an arbitrary laboratory bound; if exhausted without qualifying decrease, the case remains needs_followup with retry_available=false and requires separate review. Does not yet support additional action after a qualifying measurement pending closure, or durable authenticated evidence storage/verification. Fixture preserves overlapping days from preceding evidence; caller remains responsible for real evidence provenance, identity and trusted checkpoint. Comparisons are descriptive, not causal or a field performance estimate.

| Fabricated case | Baseline | First follow-up | Second follow-up | Result |
|---|---|---|---|---|
| Recovery | 8/700 = 11.43 | 10/700 = 14.29 | 3/700 = 4.29 | reviewed_closed via simulated separate review |
| Partial recovery | 8/700 = 11.43 | 10/700 = 14.29 | 9/700 = 12.86 | needs_followup |
| Equal to baseline | 8/700 = 11.43 | 10/700 = 14.29 | 8/700 = 11.43 | needs_followup |
| Further increase | 8/700 = 11.43 | 10/700 = 14.29 | 11/700 = 15.71 | needs_followup |
| Exposure change | 8/700 = 11.43 | 10/700 = 14.29 | 14/1400 = 10.00 | reviewed_closed via simulated separate review |
| Incomplete second measurement | 8/700 = 11.43 | 10/700 = 14.29 | unavailable | implemented; only cycle 1 verified |

Rates per 1000 transactions. First recovery scenario: -7.14 per 1000 vs baseline (-62.5%) and -10.00 per 1000 vs first follow-up (-70%). Neither real human review nor actual operational improvement asserted.

Actual verification:
- Local 46/46 tests (22 new repeated-cycle tests and 24 previous lifecycle tests) passed in 0.054 s.
- [Regression 51067915851](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51067915851/job/157680702374): 401 executions, 396 distinct identifiers, all passed, 4.747 s. 23 additional executions (22 new unit tests + one UI integration).
- [Browser 51067915868](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51067915868/job/157680702736): actual repeated-case and prior UI assertions passed on Chromium desktop 1280x800 and mobile 390x844.
- [Security 51067915856](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51067915856/job/157680702478): Bandit zero low/medium/high findings; dependency audit failed Pillow 13.0.0 CVE-2026-137940 without suppression. Latest stable checked 2026-12-22 remains [13.0.0](https://github.com/python-pillow/Pillow/releases/tag/13.0.0).
- Main checked unchanged f04baefec3853bc1c00f9bada1516f1b23bdaca0. Independent human-reviewed 200-pair corpus remains 0/200 documented; no new BGE-M3 or thesis-training claim; Stage 6 and Stage G are not approved for production. No paid activation.


## Persistent corrective-case ledger — verified 41d6d24d897a8d03a8e2c95189bc6330370378df
Added CaseStore and temporary SQLite demonstration; reuse CaseTimeline transition checks and AuditChain HMAC. SQLite table case_events_v1 uses exact (tenant,service,channel,case_id,seq) primary key, parameterized SQL, append-only application operations whitelist. Scope and role checked before reading persisted rows; caller-supplied identities and roles are not authentication. Each append takes BEGIN IMMEDIATE, loads/validates exact sequence and HMAC/context (scope/case/category/taxonomy), checks externally trusted head, executes the existing allowed transition, verifies exactly one appended event, inserts/commits and only then returns new head. Stale reader/writer, wrong key, revision/taxonomy/case mismatch, invalid JSON/sequence, suffix deletion, modified event and copied signed event to other case all fail closed against trusted head. SQL failure rolls back; two contenders with same head yielded exactly one success. Store excludes raw complaint rows (aggregates and reference tokens only), no network or DB service. Lab limit 1000 events per case; if reached requires separate review.

Actual subprocess test restored a case from an existing SQLite file using previously supplied synthetic key and trusted head via stdin. Real SQLite prototype demo reconfirmed same state needs_followup before/after reopening, then completed two corrective cycles with simulated separate closure, nine persisted events and follow-up rate 4.29/1000 in the fabricated scenario. UI database is temporary, removed at end; permanent local path is supported by the library but not configured in production.

Limitations: integrity and tamper detection do not prevent direct filesystem modification or prove external evidence contents. SQL database is not encrypted and access is not a production authorization/RLS boundary. Caller must securely preserve a key and independent latest trusted head per scoped case outside the DB. Database commit and advancing the independent head are not atomic; crash between them fails closed and needs a recovery protocol, not auto-acceptance of the DB head. Empty head is only appropriate for genuinely new cases. No device/user identity validation or actual human review here; no source text, credentials, paid activation, production storage, release approval or new BGE/learning result.

Actual verification:
- Local 70/70 tests passed (24 new persistence, 22 repeated-cycle, 24 prior lifecycle) in 0.149 s.
- [Regression 51070886736](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51070886736/job/157690867991): 426 test executions, 421 distinct identifiers, all passed, 5.117 s. 25 new executions (24 persistence tests and one UI integration).
- [Browser 51070886591](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51070886591/job/157690867712): Chromium 1280x800 and 390x844 passed SQLite roundtrip UI and prior lifecycle checks.
- [Security 51070886695](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51070886695/job/157690868225): Bandit zero low/medium/high findings; dependency audit failed on Pillow 13.0.0 CVE-2026-137940 without suppression. Latest stable checked 2026-12-22 remains [13.0.0](https://github.com/python-pillow/Pillow/releases/tag/13.0.0).
- Main unchanged f04baefec3853bc1c00f9bada1516f1b23bdaca0. Documented independent human-reviewed pairs 0/200. Stage 6 and Stage G not approved for production.


## Prepared-event recovery and evidence binding — verified cd80720d0def30d28152d5b4806267c11c42be4f
CaseStore now provides opt-in prepare/recover in addition to existing direct apply. Prepare authenticates caller-supplied operation role/scope, verifies trusted base, computes exactly one valid CaseTimeline append without storage side effect, and signs a domain-separated HMAC ticket (schema, exact case identity, category/taxonomy, operation, base, next, event). Caller must retain the exact approved ticket and latest trusted base independently before committing. Recovery requires case_recovery role/scope and verifies ticket size (64 KiB lab cap), signature, context, expected base, next head and entry. BEGIN IMMEDIATE checks actual chain against the trusted base or exact ticket next: append if not committed, confirm without duplication if already committed, refuse any other/divergent/tampered head. Normal summary still refuses a stale head; no automatic DB-head acceptance. Tested child process deliberately exited after committing via os._exit(17), then restored using separately retained ticket and confirmed exactly two events rather than duplicating the second. UI only simulates lost acknowledgement with temporary files; no real field crash or production process. A stale/replayed ticket with advanced trusted base is refused.

Trust limits: secure caller-managed key, authenticated identities and role service, independent latest checkpoint and exactly one selected pending intent per scope are prerequisites. The caller must serialize/retain intent and advance the latest trusted head durably after confirmation; no general external journal is provisioned, no atomic cross-store transaction, no backup/power-loss/production resilience guarantee. Direct apply remains supported and does not have the prepared-intent recovery guarantee. No automatic selection among divergent valid preparations, no accepting untrusted DB checkpoint. Local preview demonstrates a flushed test ticket file, not a separate failure domain.

Evidence: successful review computes canonical SHA-256 of versioned scope, period, taxonomy, policy, 14 daily coverage/denominator/count/reference entries and admitted deduplicated normalized complaint metadata (source ID, category, token, UTC timestamp). Exact duplicates/order and ignored text/foreign records do not change digest. Changed source ID or transaction reference changes it even with same category aggregate. Blocked review has no accepted digest. Detected and measured events retain digest and schema in the signed chain; summary includes baseline and per-cycle digest (older events may show None). This is a reproducible commitment to the projected metadata and reference strings used in the calculation, not raw document bytes, independent human verification, external-source truth, encryption, or proof of causal effectiveness. Raw content excluded.

Actual verification:
- Local 112/112 targeted tests passed (23 new recovery/digest tests, 70 prior case tests, 19 prior evidence screen tests) in 0.236 s.
- [Regression 51072984389](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51072984389/job/157698095491): 450 executions, 445 distinct identifiers, all passed, 6.102 s. 24 new executions (23 unit + 1 UI integration).
- [Browser 51072984417](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51072984417/job/157698095501): recovery and evidence binding assertions passed Chromium desktop 1280x800 and mobile 390x844, prior store roundtrip also passed.
- [Security 51072984607](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51072984607/job/157698096154): Bandit zero low/medium/high findings; dependency audit failed on Pillow 13.0.0 CVE-2026-137940 without suppression. Latest stable checked 2026-12-22 remains [13.0.0](https://github.com/python-pillow/Pillow/releases/tag/13.0.0).
- Main unchanged f04baefec3853bc1c00f9bada1516f1b23bdaca0. Independent human-reviewed pairs documented 0/200. No new model score, actual thesis import, external evidence authenticity claim, Stage 6/G approval, paid service or production change.
