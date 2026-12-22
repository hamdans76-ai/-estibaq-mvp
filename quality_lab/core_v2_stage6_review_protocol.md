# Stage 6 independent semantic issue review protocol (proposed)

## Scope and data
- Evaluate shared operational issue suggestions, not same incident or factual verification.
- Target at least 200 pairs, 100 same issue and 100 different/uncertain. This is a proposed pilot size, not a collected sample or statistical guarantee. Include Saudi dialect and formal Arabic, major service categories, negation, sarcasm, mixed intent, unrelated and resolved complaints. Report actual composition and source counts; evaluate representative prevalence separately when available.
- Authorized sources only: anonymized complaints supplied by an authorized organization with documented permission, or genuinely independent human-authored examples marked synthetic. Do not infer consent from public availability. Keep personally identifying details, live IDs, secrets, source links that identify people, raw real data and reviewer identity outside Git and public workflow logs. No service calls or production access.
- An independent data steward fixes pair IDs, source categories, provenance, rights confirmation and incident/group IDs privately before model output is viewed. Use opaque IDs; do not publish the linking map.

## Blinded labeling
Two independent reviewers fluent in Saudi Arabic label each text for the applicable issue, or unknown when no single specific issue is justified. They separately label each pair same issue, different issue or uncertain. No model hint, similarity score, prior predicted label or other reviewer decision visible during labeling. Record the original labels and disagreements, and have a separate adjudicator resolve the gold label or retain uncertainty. Never equate distinct issues with verified distinct incidents.
- Suggested issue categories: delivery delay, incomplete delivery, wrong item, damaged item, duplicate charge, pending refund, no support response, app failure, login failure, cancellation request, unauthorized cancellation, unknown/mixed.
- Record language variety, category, uncertainty, negation and sarcasm tags where applicable. Do not reinterpret reported claims as established facts.

## Reproducibility and separation
Freeze a versioned evaluation manifest and SHA256 checksum before inference. Compare opaque IDs, exact normalized text and group/source-event identifiers with training, development and earlier evaluation sets. Review near-duplicates separately; exact-match exclusion alone is not independence. Keep groups disjoint. Retired/inspected holdout cases become development only. Do not tune a threshold or rewrite labels after seeing predictions and then claim independent accuracy.
- Use the same model revision, embedding method, inputs and threshold across candidates. Record runtime, model checksum, sample count, true/false flags, precision, recall, F1, abstentions and reviewer agreement before adjudication. Report uncertain outcomes and their counts separately.
- Real authorized data require a separately approved isolated execution environment; existing GitHub synthetic-only evaluator intentionally rejects live pairs. Never relax that gate for convenience. Export only aggregated results, not real complaint texts.
- Proposed pilot acceptance: precision >= 90%, recall >= 75%, no cross-tenant evidence, no automatic merge/alert, and no unresolved blocking security findings. These are proposed criteria, not achieved results or sufficient for production. Require independent adjudication, adequate subgroup coverage, user release approval and database-level authorization checks.

Status: awaiting authorized sample and independent reviewers. Existing assistant-authored 12, 24 and 32-pair samples are development diagnostics only.
