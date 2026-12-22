"""Stage G: synthetic daily coverage and denominator evidence for ESQI.

The ledger validates scoped metadata and complete dates, not the truth of an
external source. No storage, credentials, network or production access.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from quality_lab.service_quality import Scope, Snapshot, WEIGHTS, measure

DEFINITIONS = {
    "csat": "rating_4_or_5_per_valid_response",
    "on_time_resolution": "resolved_within_sla_per_eligible_ticket",
    "successful_service": "success_per_eligible_attempt",
    "no_repeat_issue": "no_repeat_per_completed_followup_case",
    "stable_service": "target_met_per_complete_interval",
    "easy_service": "high_ease_per_valid_response",
}

@dataclass(frozen=True)
class MetricEvidence:
    metric: str
    favourable: int
    eligible: int
    definition: str
    source_ref: str

@dataclass(frozen=True)
class DailyEvidence:
    scope: Scope
    day: date
    status: str
    coverage_ref: str
    metrics: tuple
    transactions: int | None = None
    complaint_records: int | None = None
    transaction_ref: str | None = None
    complaint_ref: str | None = None
    synthetic: bool = True

def _ref(value):
    return isinstance(value,str) and bool(value.strip()) and len(value)<=200

def _count(v):
    return type(v) is int and v>=0

def _validate(row):
    if row.synthetic is not True:
        raise ValueError("synthetic evidence only")
    if (row.status not in ("complete","partial","unavailable")
            or not _ref(row.coverage_ref) or not isinstance(row.metrics,tuple)):
        raise ValueError("invalid daily coverage evidence")
    seen=set()
    for evidence in row.metrics:
        if (not isinstance(evidence,MetricEvidence)
                or evidence.metric not in DEFINITIONS or evidence.metric in seen
                or evidence.definition!=DEFINITIONS[evidence.metric]
                or not _count(evidence.favourable) or not _count(evidence.eligible)
                or evidence.favourable>evidence.eligible or not _ref(evidence.source_ref)):
            raise ValueError("invalid or incompatible metric evidence")
        seen.add(evidence.metric)
    for value,source in ((row.transactions,row.transaction_ref),(row.complaint_records,row.complaint_ref)):
        if value is None:
            if source is not None:
                raise ValueError("source without count")
        elif not _count(value) or not _ref(source):
            raise ValueError("count requires evidence")

def summarize(rows, scope, start, end, as_of, *, tenant, roles):
    """Return a derived Snapshot and aggregate coverage; unknown days are not zero.

    Exact scope (tenant/service/channel), exclusive end, completed days only.
    Caller's tenant and roles must be authenticated by an external adapter.
    """
    if (not isinstance(scope,Scope) or scope.tenant!=tenant
            or not isinstance(roles,(set,frozenset)) or "analyst" not in roles):
        raise PermissionError("scope denied")
    if not all(_ref(v) for v in (scope.tenant,scope.service,scope.channel)):
        raise ValueError("incomplete scope")
    if (any(type(v) is not date for v in (start,end,as_of))
            or not start<end<=as_of or (end-start).days>366):
        raise ValueError("invalid completed period")
    expected=tuple(start+timedelta(days=i) for i in range((end-start).days))
    by_day={}
    for row in rows:
        if not isinstance(row,DailyEvidence):
            raise ValueError("invalid evidence row")
        if row.scope!=scope:
            continue
        if type(row.day) is not date:
            raise ValueError("invalid evidence date")
        if not start<=row.day<end:
            continue
        _validate(row)
        if row.day in by_day:
            raise ValueError("duplicate or conflicting daily evidence")
        by_day[row.day]=row
    complete=[by_day[d] for d in expected if d in by_day and by_day[d].status=="complete"]
    coverage_complete=len(complete)==len(expected)
    metric_days={k:0 for k in WEIGHTS}
    totals={k:[0,0] for k in WEIGHTS}
    for row in complete:
        for item in row.metrics:
            metric_days[item.metric]+=1
            totals[item.metric][0]+=item.favourable
            totals[item.metric][1]+=item.eligible
    # Only completed, fully covered metric periods enter ESQI.
    counts={k:tuple(totals[k]) for k in WEIGHTS if metric_days[k]==len(expected)}
    snapshot=Snapshot(scope,start,end,counts,coverage_complete,True)
    exposure_complete=coverage_complete and all(r.transactions is not None and r.complaint_records is not None for r in complete)
    transactions=sum(r.transactions for r in complete) if exposure_complete else None
    complaint_records=sum(r.complaint_records for r in complete) if exposure_complete else None
    rate=round(1000*complaint_records/transactions,2) if exposure_complete and transactions else None
    return dict(snapshot=snapshot,quality=measure(snapshot),synthetic=True,
                expected_days=len(expected),complete_days=len(complete),
                missing_days=tuple(d.isoformat() for d in expected if d not in by_day),
                incomplete_days=tuple(d.isoformat() for d in expected if d in by_day and by_day[d].status!="complete"),
                coverage_ratio=round(len(complete)/len(expected),4),metric_days=metric_days,
                exposure_complete=exposure_complete,transactions=transactions,
                complaint_records=complaint_records,complaint_records_per_1000=rate,
                definition="accepted complaint records per 1000 same-scope transactions; not unique incidents or a percentage",
                evidence_status="synthetic_reported_metadata_not_source_verified")
