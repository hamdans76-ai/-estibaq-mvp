# Stage H (8): one-service pilot measurement preparation

Status: synthetic implementation only, not a field pilot, model evaluation or accreditation.

## Implemented

- Fixed two adjacent 28-day periods within one tenant/service/channel, with named predeclared aggregate strata. Separate aggregate eligible transactions, invitations, valid responses and favourable responses. Each eligible unit is a transaction, not a unique person.
- Reuse G's existing coverage/ESQI and complaint exposure comparison. Reconcile each complete day with the transaction denominator and CSAT favourable/valid counts. Missing, incomplete, duplicate, future, non-synthetic and inconsistent records cannot produce a complete pilot survey comparison. Periods still open do not receive estimates.
- Report invitation coverage, response rates, respondent favourable share, a conditional Wilson 95% binomial interval (minimum 30 valid responses, an exploratory reporting floor only), and worst-case eligible-unit favourable-share identification bounds under arbitrary nonresponse. The interval is not a population confidence claim: independence and probability sampling are unverified. Compare stratum response gaps and baseline eligible-transaction mix-standardized respondent favourable change; standardization does not remove within-stratum selection bias. No statistical significance, causality, representativeness, alert, human-review or deployment approval.
- Role/tenant check before scanning, exact scope filtering; no raw customer data, storage, network, production endpoint or new dependency. Authentication, source authenticity, invitation/response deduplication and complete sampling frame must be verified externally before any real pilot.

## Actual targeted local evidence

Python 3.12, 17 new tests plus 12 unchanged coverage tests, 29/29 passed in 0.049 seconds. Fixtures are fabricated; 56 daily coverage records and 112 daily stratum aggregates, 2,800 eligible transaction-units per period.

| Metric | Before (28 days) | After (28 days) |
|---|---:|---:|
| Eligible transactions | 2,800 | 2,800 |
| Invitations | 2,800 | 2,800 |
| Valid responses | 1,260 | 840 |
| Response among eligible | 45% | 30% |
| Favourable among respondents | 73.33% | 40.00% |
| Conditional Wilson 95% interval | 70.82–75.70% | 36.74–43.35% |
| Worst-case eligible favourable-share bounds | 33–88% | 12–82% |
| Within-period response gap between strata | 25 pp | 25 pp |
| Complaint records per 1,000 transactions | 20 | 20 |

Respondent favourable change -33.33 percentage points; baseline eligible-mix-standardized respondent change 0.00 pp. The constructed fixture deliberately changes stratum mix while holding each stratum's respondent favourable rate fixed. This illustrates a potential compositional confounder, not observed customer behaviour.

Test coverage includes cross-tenant and wrong-channel exclusion, wrong role denial, missing cells/dates or CSAT, inconsistency with transaction counts/CSAT, duplicate/future rows, insufficient and zero-response strata, zero exposure, and real-data flags.

Full repository regression/security/browser results for the implementing commit must be read from GitHub Actions; local results above are scoped to the two named modules. Stage 6/G remain unapproved. No change to thresholds, independent pair count or Pillow vulnerability status.

## Next

Prepare a synthetic pilot intake/operational checklist and UI preview with blocked/missing states; verify institutional authorization and privacy configuration in isolation. Plan actual four-week baseline and comparable four-week collection only after explicit field-pilot authorization; require sampling-frame verification, unique transaction-level counts, consent/rights and bias/power assessment. No client data or real field collection yet.


## Verified CI for Stage H measurement implementation (450ea0329f87712b1c18e5d6bfc5a39fc07541db)

- [Regression](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51301367021/job/158476989948): 651 test executions in 7.213 seconds, OK; compileall and challenge job passed.
- [Browser](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51301367019/job/158476989942): existing integrated preview passed at 1280x800 and 390x844. This run preceded the new Stage H standalone UI.
- [Security](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51301367058/job/158476990125): Bandit zero findings, dependency audit failed for Pillow 13.0.0 CVE-2026-137940. No fix was listed, no suppression.
- Stage 6, G, H accreditation not granted.

## Stage H standalone Arabic pilot preview (2026-12-23)

Added a separate local-only Streamlit preview (run from repository root using PYTHONPATH=. python -m streamlit run quality_lab/core_pilot_preview.py --server.address 127.0.0.1). Two isolated fictional sector scopes (retail delivery and government appointments) and seven deterministic states: complete, missing coverage, missing survey cell, ongoing second period, zero responses, contradictory denominator, denied analyst role. Reuses existing evaluate_pilot; no model or threshold change, no client upload, persistence, credentials or real field operation. Shows separate valid complaint exposure and survey availability; denies measurement for contradiction or missing authorization, omits prior aggregate output on switching to denied state. Shows 28-day periods, denominator/invitations/responses, satisfaction, conditional intervals and nonresponse bounds, within-stratum response gap, raw and fixed-mix changes, and non-interactive field authorization checklist with every gate open. Identical fabricated numerical conditions across the two sectors are demonstration inputs, not sector-specific real statistics.

Local targeted verification: Python 3.12, 26 executions in 0.097s (17 existing pilot tests + 9 new demo/format/render-contract tests; fake output recorder covers all 14 combinations). Compileall passed. Actual Streamlit AppTest (3 added tests) and Playwright checks at 1280x800 and 390x844 were added to existing branch CI; pending execution for the implementing commit. No real browser or AppTest success claimed from local tests. No production access, paid service, real data, or field-pilot consent. Role check is synthetic, not actual institutional authentication.

Next: verify new CI, then prepare authenticated institutional pilot intake and privacy/operational verification using only synthetic records and approved isolated resources. Keep release gates pending.


## Verified standalone UI CI (4d50d29c1960369a6c9935d18a22814d5f67aa31)

- [Regression](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51303609134/job/158484625837): 663 executions in 18.737 seconds, completed successfully.
- [Browser](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51303609185/job/158484625702): new Stage H standalone scenarios passed desktop 1280x800 and mobile 390x844; browser job succeeded.
- [Security](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51303609289/job/158484633391): Bandit no findings, dependency audit failed on Pillow 13.0.0 CVE-2026-137940. No suppression; official corrected version not established by this run.

## Stage H scoped pilot access and aggregate privacy boundary (2026-12-23)

Added core_pilot_access with server-owned pilot registry, exact plan-version SHA-256 binding (not an access token), one active purpose-bound grant per authenticated principal/pilot and current tenant analyst membership using the existing resolver. Registry entry, plan start, tenant/service/channel/strata, revision, synthetic flag and enabled status are checked. Deny missing, expired, future, revoked, ambiguous or changed grants before invoking the aggregate provider. UTC date from trusted server time determines observed period. Reject oversized, foreign tenant/service/channel, out-of-plan, wrong-type or non-synthetic provider rows rather than silently accept cross-scope data. Reuse evaluate_pilot; no raw records or source references returned. Audit attempt, authorization, denial/error and completion using domain-separated HMAC pseudonyms and timestamp without raw IDs, measurements or exception messages. A failed pre-read audit prevents reading; failed completion audit prevents return. Pseudonymization is not anonymization. The existing standalone synthetic preview now calls this boundary with temporary fictional membership/grants, ephemeral key and in-memory audit list; no actual identity authentication, bearer token issuance, external consent or live data source. No durable audit store, atomic revocation while a request is in flight, rate limiting, key rotation, small-cell disclosure protection, field deployment or privacy certification is claimed. External trusted authentication, source rights, secure server registry and audit durability remain prerequisites.

Targeted local Python 3.12: 50 test executions passed in 0.140 seconds, including 24 new scoped access tests, 17 existing pilot tests and 9 existing demo/format/render-contract tests; compileall passed. Tests exercise denied provider reads, membership/grant expiration/revocation/ambiguity, version and scope mismatches, wrong-provider batches, audit failure before/after read, pseudonym key separation and provider error sanitization. Full CI and post-integration browser results pending for this commit.

Next: isolated durable institutional pilot registry/audit and operational recovery rehearsal, including revocation consistency and database scope isolation. Continue other release readiness tasks without closing independent review or dependency gates.


## Verified scoped access CI (b4c2276425657bcb2a61bb0a0a6238d97b29702e)

- [Regression](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51305707357/job/158491707585): 687 executions in 12.088 seconds, succeeded.
- [Browser](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51305707501/job/158491709140): Stage H scenarios passed Chromium desktop 1280x800 and mobile 390x844.
- [Security](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51305707667/job/158491709365): Bandit no findings; dependency audit failed on Pillow 13.0.0 CVE-2026-137940. No suppression or confirmed patched release.

## Stage H durable synthetic configuration and access journal (2026-12-23)

Added core_pilot_store using SQLite and the existing AuditChain; bounded journal (1,000 entries, config max 100 records per category and 64 KiB). Domain-separated HMAC chain/audit keys bind a logical store ID. Trusted operator holds external key and current checkpoint; never use inferred DB head, reject stale/tampered/truncated/copied journals or wrong store identity/key. Configuration is a complete canonical append-only snapshot of fictional memberships, plan entries and grants, validated and restricted to lab-prefixed principal/tenant/pilot identifiers. Only caller-authenticated pilot_admin can configure; no real identity provider. CONFIG events contain fictional identifiers; ACCESS events contain pseudonyms and generic outcomes only, not raw measurement, evidence references or exception text. This is not encryption or anonymization. No production database, client records, authentication credentials or external service.

Run holds SQLite writer transaction through verification, current authorization, bounded offline provider read, validation and audit append. Return aggregate result and next checkpoint only after commit. Denial/error commits pseudonymous audit without delivering a report. Config/revocation and pilot reads are serialized at transaction commit; stale writers rejected. No onboard real users, network calls, automatic approval, or revocation of already returned results. The bounded trusted provider must be read-only and short-running; no real-time distributed revocation guarantee. Audit attempt inside the transaction is rolled back if process exits before commit, rather than being a separately durable pre-read receipt. If commit succeeds but the independently trusted checkpoint is lost, verification fails closed; do not automatically adopt DB contents. No protected external checkpoint service, automatic reconciliation of lost head, key rotation, durable production audit, field data deletion policy, or actual database RLS is claimed. The standalone UI still uses its prior in-memory lab adapter; the store is a new isolated prototype.

Actual local verification: 53/53 targeted executions in 0.517 s (20 new store tests, 24 existing access tests, 9 existing demo/render-contract tests); compileall passed. Includes process restart with independently saved checkpoint, actual separate Python process exit before commit (rollback and retry) and after commit before checkpoint handoff (stale trusted head blocks access), concurrent revocation stale-writer conflict, persistent revocation, cross-tenant rejection, audit insertion failure rollback, capacity limit, wrong store/key and altered/truncated state. New full CI pending.

Next: design a bounded recoverable external checkpoint handoff and operational restore procedure, then proceed to provisional release evidence matrix and isolated readiness rehearsal. Existing Stage 6 and later accreditation gates remain pending.


## Verified durable journal CI (a4f2f0e246e8797956a1574d6534901ccc930a30)

- [Regression](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51306747768/job/158495253515): 707 executions in 13.875 seconds, succeeded.
- [Browser](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51306747809/job/158495253551): Stage H scenarios passed 1280x800 desktop and 390x844 mobile.
- [Security](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51306747830/job/158495253685): Bandit no findings; dependency audit failed on Pillow 13.0.0 CVE-2026-137940, no suppression.

## Stage H exact external checkpoint handoff (2026-12-23)

Optional trusted handoff sink for configure/run receives a bounded, domain-separated HMAC ticket binding the exact old and new journal checkpoints and operation while SQLite writer transaction is still open; no result/identity/aggregate data in receipt. Sink failure aborts transaction. The local Linux handoff helper fsyncs a separate trusted directory file, atomically publishes pending intent without clobbering previous intent, and requires its independently initialized checkpoint to match base. Recovery accepts only the independently trusted base or already acknowledged next head, validates signed exact intended checkpoint, chain prefix and exact operation suffix, distinguishes not_committed vs committed; no report re-delivery, provider replay, automatic trust of DB heads, or new data access. Durable checkpoint publication precedes pending removal; retry after interrupted cleanup confirms exact intended head. Unknown, divergent, advanced, rolled-back, missing/untrusted or tampered state blocks; pending ticket preserved on conflict. Prior non-handoff API retained; a missing independent trusted checkpoint and/or ticket still fails closed. External key and directory integrity, serialized operator access, independently protected backups, durable failure handling and production multiwriter/auth remain external; this is a local prototype, not an independent protected service, encryption, disaster-recovery certification or real auth.

Local Python 3.12: 60/60 targeted tests in 0.531 seconds (16 new handoff, 20 existing store, 24 existing access tests); compileall passed. Includes actual child process exit after fsync before SQLite commit (old trusted head retained, no result), actual exit after SQLite commit before external head publication (exact prepared next head recovered), recovery after checkpoint publication before cleanup, denial/error commit, key/store/ticket/base tampering, no-overwrite, divergence/rollback, missing external head, and sink failure rollback. CI for implementing commit pending. Standalone UI remains the prior synthetic in-memory adapter, not a real durable deployment.

Started a provisional Stage 9 readiness evidence register in core_v2_stage9_readiness.md, distinct from formal accreditation. No production/main, field data, paid service, thresholds or model training changed.
