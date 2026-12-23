# Synthetic model monitoring and guarded learning (2026-12-23)

Prior training/registry compares a candidate against a holdout and does not
automatically activate. It did not monitor whether the currently identified
model's observed quality deteriorated over time. Add opt-in
`quality_lab/core_model_monitor.py` with no change to legacy APIs or
production. Actual authenticated model identity and human review remain
external prerequisites.

## Contract and thresholds (proposed laboratory policy only)

- Compare adjacent completed seven-day UTC observation windows, exact
  tenant/service/channel, active version and caller-pinned SHA-256 model
  identity. Synthetic monitor_only rows; scoped rights metadata, unique
  IDs/groups/exact normalized text within and across windows. Reviewed
  labels and predictions separate, timestamp of label review must follow
  observation and be no later than evaluation. Unreviewed observations
  must not carry label/reviewer metadata. Never infer a label from model output.
- Trusted caller independently pins reference manifest before current
  observation. Manifest binds version/digest/scope/window and sorted
  synthetic observations, not the truth of metadata. Return aggregate
  counts, metrics and manifest digests, no raw complaint/reviewer ID.
  Exact normalization/group checks do not establish semantic/pretraining
  independence or real reviewer identity. No verified population coverage.
- All submitted observations must have reviewed label metadata and at
  least 20 per class (60 total minimum) in each window for quality metrics;
  no metric for partial or insufficient labels. Explicit model abstentions
  count as misses for recall and F1; prediction coverage is separately
  measured. Distribution total variation (including abstention) is
  descriptive, not evidence of concept drift or accuracy by itself.
- Detect F1 drop >= .05, negative recall drop >= .10, prediction coverage
  drop >= .10, prediction distribution TVD >= .20. Also block stable but
  poor quality: macro-F1 below .70, negative recall below .80 or prediction
  coverage below .80 in either window. These are chosen lab guardrails,
  not calibrated deployment thresholds or statistical significance tests.
- Only no_threshold_breach opens the explicit guarded training path.
  Insufficient evidence or any threshold breach freezes this path pending
  human investigation; no automatic remediation, training, approval,
  rollback or activation. `train_monitored` recomputes the gate, requires
  analyst AND model_reviewer context, scopes both training and holdout,
  snapshots monitor windows privately, and rejects any overlap by ID,
  group or normalized text before invoking existing reviewed training.
  Monitor rows never train or evaluate a new model. Legacy training APIs
  remain unchanged and must not be treated as protected by this optional
  interlock. The candidate archive remains governed by prior job and
  existing human-review registry; returned diagnostic includes monitor
  reference/current digests, not an externally authenticated archive receipt.
- Scope and model identity supplied by trusted lab caller; no production
  auth, active artifact loading, live feedback, deployment or paid service.

## Actual local tests

`python -m unittest -q test_core_model_monitor test_core_review_training test_core_model_registry test_core_learning_job test_core_release_integration test_core_release_gate test_core_text_risk`

Python 3.12: 71/71 test executions in 0.211 s (17 new monitor tests,
10 previous review-training/registry/job tests, 44 earlier integrated,
readiness and text-risk tests); compileall passed.

Fabricated adjacent windows (60 each, 20 per sentiment, 120 total per
comparison). Labels and predictions are explicitly constructed solely to
exercise the guard; these values are not a model accuracy measurement or
human reviewed evidence.

| Scenario | Reference macro-F1 / negative recall | Current macro-F1 / negative recall | Outcome |
|---|---:|---:|---|
| Stable perfect fixture | 1.000 / 1.000 | 1.000 / 1.000 | no threshold breach, no automatic training |
| Injected negative errors (5 wrong + 5 abstentions) | 1.000 / 1.000 | 0.851852 / 0.500 | review required; training denied before job |
| All abstain in current window | 1.000 / 1.000 | 0 / 0 | review required |
| Stable poor both windows | 0 / 0 | 0 / 0 | review required despite zero change |
| One current observation without reviewed label (59/60) | 1.000 / 1.000 | not reported | insufficient evidence; training blocked |

Current degraded prediction coverage 55/60 = 91.67%; flags include
macro-F1 decline, negative recall decline and recall below floor. Input
scope/model/time mismatch, duplicate/cross-cohort leakage, wrong pin,
unreviewed label injection and training/holdout overlap are refused.
No raw text or test reviewer metadata returned. A separate actual tiny
scikit-learn training call using three fabricated training and three
fabricated holdout texts passed through the stable guard, archived a
candidate and left the active fixture version unchanged, pending human
review. The degraded guard did not call the training function or create
archive files. A training iterator mutation test verified copied
monitor observations remain excluded.

## Merge review checkpoints requested by user

1. Before review: explicitly include core_text_risk vs legacy structured
   path comparison, exact-version tests, independent complaint evidence,
   migration/compatibility and rollback checklist.
2. During review: present both paths and actual evidence; log reviewer
   findings, resolve deficiencies in lab, obtain user's decision. Do not
   equate passing synthetic CI with formal review start.
3. After documented review: present conditional merge/replacement
   decision, candidate tests and rollback plan. No automatic action;
   require independent gates and explicit user authorization before any
   production change. If review is unsuccessful, keep previous path.

Existing hourly Estibaq follow-up updated to notify at these stages when
confirmed, not every hour without change. No separate automation slot used.
The Stage 6 independent 200-pair requirement and Pillow audit remain
open. This work does not add any human-reviewed pairs or establish
BGE-M3 or sentiment accuracy on real complaints.
