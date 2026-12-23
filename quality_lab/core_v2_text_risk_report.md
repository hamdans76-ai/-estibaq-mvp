# Opt-in text-to-risk integration (2026-12-23)

The prior six-module integration exposed a substantive gap: the existing
risk and agent paths require upstream structured sentiment/category. The
new optional synthetic path feeds raw complaint text directly into the
review policy using the existing Saudi rules and the versioned issue
hint v3, not a new trained or calibrated model. This extends the lab,
not formal Stage 9 approval or authorization to modify production.

## Contract

- Call `core_pipeline.run` (or trusted `run_authorized` adapter) with
  `text_risk_scope=Scope(tenant, service, channel)`. Every admitted
  synthetic record must explicitly match scope, tenant, channel/source,
  kind=complaint, is_test=True. The extra result is `text_risk_review`;
  old `risk` and `agents` fields are intentionally unchanged and remain
  dependent on supplied structured metadata. The new route alone does
  exact service/channel filtering. It uses no untrusted sentiment,
  category, urgency or verified-evidence assertions.
- To count a text candidate, require a rule-only negative sentiment AND
  exactly one supported specific issue via issue hint v3 AND no dialect
  ambiguity signal. Cancellation requests, mixed intent, questions,
  negations, hypothetical/quoted or uncertain language abstain. These
  limited rules are not a general guarantee about Arabic interpretation.
  No root-cause verification, automatic alert, agent action, prediction
  probability or confidence claim. Candidate tiers are yellow at three
  and orange at five distinct available author tokens in 24 hours, as
  in the existing lab pattern rule. These tokens do not prove distinct
  people or incidents.
- Optional `text_risk_ledger` and `text_risk_end` must be provided
  together; the exclusive completed UTC date defines adjacent 7-day
  periods. Reuse the existing exposure/reconciliation gate rather than
  introducing another weekly formula. Preserve abstained records with
  null category for daily complaint-count reconciliation. Incomplete
  coverage, mismatched counts, small exposure, increased transaction
  volume without increased rate, one-day surges or single-token
  concentration cannot create weekly review candidates. No causal
  inference or significance claim.
- Bounded to 10,000 input rows. Exact scoped conflicts, invalid scoped
  source IDs/timestamps block the new route. Missing/invalid author
  tokens cannot contribute to distinct-token counts. Future rows are
  excluded. Non-test/foreign/other service/other channel rows are
  filtered before classification. New output is aggregate-only.
  The existing weekly digest covers scoped metadata projection, not
  external authenticity or the source text itself. The caller must
  ensure true identity, scope and ledger completeness outside the lab.

## Observed local regression and single-process latency

Run from repository root:
`python -m unittest -q test_core_text_risk test_core_release_integration test_core_release_gate`

44/44 executions in 0.097 seconds (15 new text-risk tests, 6 integrated
tests, 23 release-gate tests); compileall passed. Tests cover absent or
forged upstream labels, mixed/ironic/negated/unconfirmed statements,
missing or conflicting metadata, exact tenant/service/channel filtering
before NLP, duplicate/time boundaries, authenticated opt-in, no raw
identifiers in new aggregate route, weekly coverage and rate guards.

Specific fabricated weekly fixture: 700 transactions in each period,
2 previous vs 8 current delivery-delay candidates (2.86 vs 11.43 records
per 1000; increase 8.57 per 1000); spread across four current days and
eight distinct fixture tokens, all existing checks pass. When eight
current texts were replaced with noncomplaint praise, eight records
were uncategorized but ledger reconciliation still passed, with no
review candidate. Larger exposure, single-day concentration,
single-token concentration, incomplete coverage, and missing recorded
complaint exercises did not create a review candidate.

Measured local Python 3.12, single process, no I/O/inference service,
three repeats after one warm-up, preconstructed synthetic rows with
alternating "طلبي ما وصل" and "هل طلبي ما وصل", unique fixture tokens,
same timestamp/scope. Timed the new daily review including intake,
classification and pattern aggregation, not full pipeline or weekly
ledger, model training, BGE-M3, HTTP, DB, concurrent requests, memory
or production load. Half the rows produced text candidates and half
abstained, as constructed; this is not accuracy or human evaluation.

| Rows | Candidates / abstentions | Three actual durations (ms) | Median (ms) | Rows/s from median |
|---:|---:|---|---:|---:|
| 100 | 50 / 50 | 4.17, 4.01, 4.03 | 4.03 | 24,788 |
| 1,000 | 500 / 500 | 39.44, 38.08, 38.09 | 38.09 | 26,252 |
| 10,000 | 5,000 / 5,000 | 403.77, 435.79, 430.60 | 430.60 | 23,223 |

Reproduce with `review_text_risk` and the fixture structure in
`test_core_text_risk.py`: use distinct IDs and tokens, alternate the
two texts above at the fixed UTC timestamp, construct rows before
starting perf_counter, execute sequentially three times, use the
median without time-based pass thresholds. These are descriptive
measurements for tiny repeated texts, not capacity or latency SLA.

Remaining: test realistic diverse text lengths and sources using
authorized independent evidence, measure actual end-to-end concurrent
workload separately, and review interface/production IAM only in a
separately authorized environment. No change to the independent
200-pair requirement (0 verified at last check) or failing Pillow
dependency gate. No BGE score, predictive performance, commercial
readiness or human labels are inferred from these synthetic tests.
