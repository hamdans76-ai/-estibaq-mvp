"""Offline synthetic comparison and reversible review-view rehearsal.

Both laboratory policies consume the same authorized provider snapshot via
scoped_run. No external API, notification, database write, production control,
model promotion, accuracy claim or authorization to replace the main app.
"""
from copy import deepcopy

from quality_lab.core_scoped_pipeline import scoped_run
from quality_lab.core_text_risk import ISSUES

COMPARISON_POLICY = "scoped-engine-review-v1"
VIEWS = ("legacy_structured", "parallel", "text_review")
TIERS = {"yellow", "orange"}


def _counts(candidates, *, text):
    known = {}
    unmapped = 0
    for candidate in candidates:
        if text:
            issue = candidate["issue"]
            count = candidate["distinct_author_tokens"]
            tier = candidate["review_tier"]
            if candidate["status"] != "pending_human_review":
                raise ValueError("unexpected text status")
        else:
            issue, count, tier = candidate
        if (type(issue) is not str or type(count) is not int or count < 3
                or tier not in TIERS):
            raise ValueError("unexpected review candidate")
        if issue not in ISSUES:
            if text:
                raise ValueError("unexpected text issue")
            # Arbitrary upstream category labels can contain sensitive strings.
            # Count unmappable groups without emitting their labels.
            unmapped += 1
            continue
        if issue in known:
            raise ValueError("duplicate review issue")
        known[issue] = dict(issue=issue, distinct_author_tokens=count, tier=tier)
    return known, unmapped


def compare_result(result):
    """Project only canonical 24-hour aggregate comparison from trusted result.

    An unavailable/blocked text route is NOT a negative result, and an unknown
    legacy label is NOT silently mapped to a new taxonomy. Count differences
    do not establish false positives, recall, truth or incident identity.
    """
    if (type(result) is not dict or result.get("synthetic") is not True
            or result.get("scope_boundary") != "exact_scoped_provider_v1"):
        raise ValueError("scoped synthetic comparison required")
    review = result.get("text_risk_review")
    if (type(review) is not dict or review.get("synthetic") is not True
            or review.get("review_only") is not True
            or any(review.get(k) is not False for k in
                   ("auto_alert","auto_escalation","forecast","human_verified"))):
        raise ValueError("review-only text result required")
    legacy,unmapped=_counts(result["risk"]["patterns"],text=False)
    legacy_view=dict(status="review_only",known_candidates=list(legacy.values()),
                     unmapped_candidate_groups=unmapped,
                     historical_replacement_validated=False)
    base=dict(policy=COMPARISON_POLICY,synthetic=True,scope_boundary="exact_scoped_provider_v1",
              comparison_window_hours=24,legacy=legacy_view,accuracy_established=False,
              production_switch_authorized=False,auto_alert=False,auto_escalation=False)
    if review.get("status")=="blocked":
        if review.get("daily") is not None:
            raise ValueError("blocked review includes daily result")
        # Known internal reasons only; never propagate arbitrary error/label text.
        reason=review.get("blocked_reason")
        if reason not in ("invalid_source_id","conflicting_source_ids","invalid_scoped_timestamp"):
            reason="review_unavailable"
        return dict(base,status="not_comparable",text=dict(status="blocked",reason=reason,
                    candidates=None,scoped_records=None,abstained=None,weekly_status=None),
                    comparison=None)
    daily=review.get("daily")
    if review.get("status")!="review_only" or type(daily) is not dict:
        raise ValueError("unexpected text review state")
    text,_=_counts(daily["review_candidates"],text=True)
    weekly=review.get("weekly")
    weekly_status=weekly.get("status") if type(weekly) is dict else None
    if weekly_status not in (None,"blocked","review_only"):
        raise ValueError("unexpected weekly state")
    rows=[]
    for issue in sorted(legacy.keys()|text.keys()):
        a,b=legacy.get(issue),text.get(issue)
        reason=("legacy_only" if b is None else "text_only" if a is None
                else "same_count_and_tier" if a==b else "different_count_or_tier")
        rows.append(dict(issue=issue,legacy=a,text=b,relationship=reason))
    # No matching score/accuracy claim even if all groups agree.
    return dict(base,status="review_only",text=dict(status="review_only",
                candidates=list(text.values()),scoped_records=daily["scoped_records"],
                abstained=daily["abstained"],weekly_status=weekly_status),
                comparison=rows)


def compare_engines(principal,scope,now,*,memberships,grants,read_scoped,audit_sink,audit_key,
                    weekly_end=None):
    """Single authenticated provider read; do not independently resample inputs."""
    result=scoped_run(principal,scope,now,memberships=memberships,grants=grants,
                     read_scoped=read_scoped,audit_sink=audit_sink,audit_key=audit_key,
                     mode="text",weekly_end=weekly_end)
    return compare_result(result)


def review_view(report,mode):
    """An internal read-only projection, NOT a serving-engine selector."""
    if (mode not in VIEWS or type(report) is not dict
            or report.get("policy")!=COMPARISON_POLICY or report.get("synthetic") is not True
            or report.get("production_switch_authorized") is not False
            or report.get("auto_alert") is not False or report.get("auto_escalation") is not False):
        raise ValueError("invalid laboratory view selection")
    projected=dict(mode=mode,synthetic=True,review_only=True,production_switch_authorized=False,
                   auto_alert=False,auto_escalation=False,comparison_status=report["status"])
    if mode in ("legacy_structured","parallel"):
        projected["legacy"]=deepcopy(report["legacy"])
    if mode in ("text_review","parallel"):
        projected["text"]=deepcopy(report["text"])
    if mode=="parallel":
        projected["comparison"]=deepcopy(report["comparison"])
    return projected


def rehearse_views(report):
    """Return before/parallel/candidate/rollback snapshots without activation.

    Text-only view stays explicitly blocked when the text route is blocked;
    do not quietly substitute old output. Rollback is an explicit UI rehearsal,
    not deployment or durable state migration.
    """
    before=review_view(report,"legacy_structured")
    parallel=review_view(report,"parallel")
    candidate=review_view(report,"text_review")
    rollback=review_view(report,"legacy_structured")
    return dict(before=before,parallel=parallel,candidate=candidate,rollback=rollback,
                exact_view_restoration=rollback==before,production_changed=False)
