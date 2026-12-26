"""Descriptive same-scope period comparison for synthetic coverage ledgers.
No statistical significance, verified causality, or automatic alert decision.
"""
from quality_lab.service_quality import Scope, Snapshot

DEFINITION = "accepted complaint records per 1000 same-scope transactions; not unique incidents or a percentage"


def _sign(a, b):
    return "increase" if a>b else "decrease" if a<b else "unchanged"


def _snapshot(ledger, tenant, roles):
    if not isinstance(ledger,dict) or not isinstance(ledger.get("snapshot"),Snapshot):
        raise ValueError("invalid coverage summary")
    s=ledger["snapshot"]
    if (not isinstance(s.scope,Scope) or s.scope.tenant!=tenant
            or not isinstance(roles,(set,frozenset)) or "analyst" not in roles):
        raise PermissionError("scope denied")
    if s.synthetic is not True or ledger.get("synthetic") is not True:
        raise ValueError("synthetic evidence required")
    if ledger.get("definition")!=DEFINITION:
        raise ValueError("incompatible exposure definition")
    return s


def _exposure(ledger, snapshot):
    if ledger.get("exposure_complete") is not True:
        return None
    period=(snapshot.end-snapshot.start).days
    if (snapshot.coverage_confirmed is not True or period<=0
            or ledger.get("expected_days")!=period or ledger.get("complete_days")!=period
            or ledger.get("missing_days")!=() or ledger.get("incomplete_days")!=()):
        raise ValueError("exposure completeness inconsistent")
    n,c=ledger.get("transactions"),ledger.get("complaint_records")
    if type(n) is not int or type(c) is not int or n<0 or c<0:
        raise ValueError("invalid exposure counts")
    if n==0:
        return None
    if ledger.get("complaint_records_per_1000")!=round(1000*c/n,2):
        raise ValueError("inconsistent exposure rate")
    return n,c


def compare_exposure(before,after,*,tenant,roles):
    """Consume only trusted in-memory summaries from the synthetic ledger.
    Never use rounded rates to determine direction. No model/risk threshold changes.
    """
    a,b=(_snapshot(x,tenant,roles) for x in (before,after))
    if a.scope!=b.scope or a.end!=b.start or a.end-a.start!=b.end-b.start or a.start>=a.end:
        raise ValueError("require adjacent equal length periods in the same scope")
    left,right=_exposure(before,a),_exposure(after,b)
    out=dict(status="insufficient_exposure",definition=DEFINITION,synthetic=True,
             before=None,after=None,rate_delta_per_1000=None,relative_rate_change_pct=None,
             count_direction=None,rate_direction=None,volume_direction=None,
             direction_conflict=None,statistical_significance_established=False,auto_alert=False)
    if left is None or right is None:
        return out
    n1,c1=left; n2,c2=right
    cross2,cross1=c2*n1,c1*n2
    rate_direction=_sign(cross2,cross1)
    count_direction=_sign(c2,c1)
    return dict(out,status="descriptive_review_only",
                before=dict(transactions=n1,complaint_records=c1,rate_per_1000=round(1000*c1/n1,2)),
                after=dict(transactions=n2,complaint_records=c2,rate_per_1000=round(1000*c2/n2,2)),
                rate_delta_per_1000=round(1000*(cross2-cross1)/(n1*n2),2),
                relative_rate_change_pct=round(100*(cross2-cross1)/cross1,2) if c1 else None,
                count_direction=count_direction,rate_direction=rate_direction,
                volume_direction=_sign(n2,n1),
                direction_conflict=(count_direction!=rate_direction))


def compare_adaptive_evidence(before, after, *, tenant, roles):
    """Reuse existing authorization, scope and coverage checks.
    Evidence is exploratory; repeated testing and seasonality unadjusted.
    """
    from quality_lab.adaptive_rate_evidence import rate_evidence
    comparison = compare_exposure(before, after, tenant=tenant, roles=roles)
    evidence = None
    if comparison["status"] == "descriptive_review_only":
        a, b = comparison["before"], comparison["after"]
        evidence = rate_evidence(a["transactions"], a["complaint_records"],
                                 b["transactions"], b["complaint_records"])
    return dict(comparison=comparison, evidence=evidence,
                auto_alert=False, release_authorized=False)
