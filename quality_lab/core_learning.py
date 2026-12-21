"""Synthetic candidate evaluation gate. Never trains or deploys models."""
from math import isfinite

def evaluate_candidate(baseline, candidate, *, holdout_id, reviewed, leakage_free):
    keys = ('macro_f1', 'negative_recall')
    if not holdout_id or reviewed is not True or leakage_free is not True:
        return 'blocked'
    for metrics in (baseline, candidate):
        for key in keys:
            value = metrics.get(key)
            if type(value) not in (int, float) or not isfinite(value) or not 0 <= value <= 1:
                return 'blocked'
    if any(candidate[k] < baseline[k] for k in keys):
        return 'rejected'
    if not any(candidate[k] > baseline[k] for k in keys):
        return 'no_improvement'
    return 'pending_human_review'
