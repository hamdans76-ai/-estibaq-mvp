"""Evidence-linked escalation *review* for synthetic completed UTC weeks.

Heuristics are fixed laboratory probes, not calibrated risk probabilities or alerts.
The caller must authenticate tenant/roles and verify ledger/source evidence elsewhere.
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from datetime import date, timedelta, timezone
from itertools import islice
from quality_lab.core_coverage_ledger import summarize
from quality_lab.core_exposure_compare import compare_exposure
from quality_lab.core_intake import deduplicate
from quality_lab.service_quality import Scope
from qeu_monitoring import parse_stamp

POLICY = "weekly-review-lab-0.1"
DAYS = 7
MIN_TRANSACTIONS = 100
MIN_RECORDS = 5
MIN_TOKENS = 3
MIN_DAYS = 2
MIN_DELTA = 2  # per 1000 transactions
MAX_ROWS = 10000
MAX_LEDGER = 1000
EVIDENCE_SCHEMA = "weekly-input-projection-v1"


def _bounded(rows, maximum):
    captured=list(islice(rows,maximum+1))
    if len(captured)>maximum:
        raise ValueError("lab input bound exceeded")
    return captured


def _valid_token(value):
    return isinstance(value,str) and 0<len(value)<=200 and value==value.strip()


def review_escalation(ledger_rows, complaint_rows, scope, end, as_of, *, tenant, roles, categories):
    """No cross-channel aggregation; record/author tokens are not unique incidents/persons."""
    if (not isinstance(scope,Scope) or scope.tenant!=tenant
            or not isinstance(roles,(set,frozenset)) or "analyst" not in roles):
        raise PermissionError("scope denied")
    if (type(end) is not date or type(as_of) is not date or end>as_of
            or not isinstance(categories,(set,frozenset)) or not categories
            or not all(_valid_token(c) for c in categories)):
        raise ValueError("invalid period/category configuration")
    mid=end-timedelta(days=DAYS)
    start=mid-timedelta(days=DAYS)
    ledgers=_bounded(ledger_rows,MAX_LEDGER)
    a=summarize(ledgers,scope,start,mid,as_of,tenant=tenant,roles=roles)
    b=summarize(ledgers,scope,mid,end,as_of,tenant=tenant,roles=roles)
    exposure=compare_exposure(a,b,tenant=tenant,roles=roles)
    base=dict(policy=POLICY,synthetic=True,auto_alert=False,auto_escalation=False,
              statistical_significance_established=False,review_candidates=[],
              blocked_reason=None,category_results=[],prior_complete_days=a["complete_days"],
              current_complete_days=b["complete_days"])
    if exposure["status"]!="descriptive_review_only":
        return dict(base,status="blocked",blocked_reason="incomplete_exposure")
    n1=exposure["before"]["transactions"]; n2=exposure["after"]["transactions"]
    if min(n1,n2)<MIN_TRANSACTIONS:
        return dict(base,status="blocked",blocked_reason="small_exposure")
    selected=[]
    for row in _bounded(complaint_rows,MAX_ROWS):
        if not isinstance(row,dict) or row.get("scope")!=scope or row.get("tenant")!=tenant or row.get("is_test") is not True:
            continue
        if row.get("source_type")!=scope.channel or row.get("kind")!="complaint":
            continue
        stamp=parse_stamp(row.get("published_at")).astimezone(timezone.utc).date()
        if not start<=stamp<end:
            continue
        if not _valid_token(row.get("source_id")):
            raise ValueError("invalid scoped complaint ID")
        category=row.get("category")
        if category is not None and (not isinstance(category,str) or category not in categories):
            raise ValueError("unknown complaint category; use explicit None")
        token=row.get("author_token")
        if token is not None and not _valid_token(token):
            raise ValueError("invalid author token")
        # Select only necessary fields. Never consume sentiment/urgency/claimed verification.
        selected.append(dict(scope=scope,tenant=tenant,is_test=True,source_type=scope.channel,
                             source_id=row["source_id"],category=category,author_token=token,
                             published_at=parse_stamp(row["published_at"]).astimezone(timezone.utc).isoformat()))
    intake=deduplicate(selected,tenant)
    if intake["conflicts"]:
        return dict(base,status="blocked",blocked_reason="conflicting_source_ids")
    actual=Counter()
    previous=Counter()
    current=defaultdict(list)
    unknown=0
    for row in intake["rows"]:
        day=parse_stamp(row["published_at"]).date()
        actual[day]+=1
        cat=row["category"]
        if cat is None:
            unknown+=1
        elif day<mid:
            previous[cat]+=1
        else:
            current[cat].append((day,row["author_token"]))
    # Reconcile each day; equal aggregate totals are insufficient.
    expected={r.day:r.complaint_records for r in ledgers if r.scope==scope and start<=r.day<end}
    if any(actual[d]!=v for d,v in expected.items()):
        return dict(base,status="blocked",blocked_reason="daily_record_mismatch")
    # Hash only the canonical, scoped projection used by the review.
    # This binds the admitted metadata and source-reference strings, not raw
    # complaint content or external authenticity. Order and exact duplicates
    # do not alter the accepted projection.
    manifest=dict(schema=EVIDENCE_SCHEMA,policy=POLICY,
        scope=[scope.tenant,scope.service,scope.channel],
        start=start.isoformat(),end=end.isoformat(),categories=sorted(categories),
        days=sorted([dict(day=r.day.isoformat(),status=r.status,coverage_ref=r.coverage_ref,
                          transactions=r.transactions,complaint_records=r.complaint_records,
                          transaction_ref=r.transaction_ref,complaint_ref=r.complaint_ref)
                     for r in ledgers if r.scope==scope and start<=r.day<end],key=lambda r:r["day"]),
        complaints=sorted([dict(source_id=r["source_id"],category=r["category"],
                                author_token=r["author_token"],published_at=r["published_at"])
                           for r in intake["rows"]],key=lambda r:r["source_id"]))
    digest=sha256(json.dumps(manifest,sort_keys=True,separators=(",",":"),ensure_ascii=False,
                              allow_nan=False).encode("utf-8")).hexdigest()
    results=[]
    for cat in sorted(categories):
        p=previous[cat]; c=len(current[cat])
        days={d for d,_ in current[cat]}
        tokens=Counter(t for _,t in current[cat] if t is not None)
        unknown_tokens=c-sum(tokens.values())
        dominant=max(tokens.values(),default=0)
        # Rates use all transactions in the same channel/service, not category-specific exposure.
        numer=c*n1-p*n2
        doubled=(p==0 and c>0) or (p>0 and c*n1>=2*p*n2)
        checks=dict(record_floor=c>=MIN_RECORDS,
                    rate_delta=1000*numer>=MIN_DELTA*n1*n2,
                    rate_doubled_or_new=doubled,active_days=len(days)>=MIN_DAYS,
                    distinct_tokens=len(tokens)>=MIN_TOKENS,complete_tokens=unknown_tokens==0,
                    no_single_token_majority=(c>0 and 2*dominant<=c))
        results.append(dict(category=cat,previous_records=p,current_records=c,
                            previous_rate=round(1000*p/n1,2),current_rate=round(1000*c/n2,2),
                            delta=round(1000*numer/(n1*n2),2),
                            active_days=len(days),distinct_author_tokens=len(tokens),
                            unknown_author_records=unknown_tokens,checks=checks,
                            review_candidate=all(checks.values())))
    return dict(base,status="review_only",category_results=results,
                review_candidates=[r["category"] for r in results if r["review_candidate"]],
                exact_duplicates=intake["duplicates"],uncategorized_records=unknown,
                prior_transactions=n1,current_transactions=n2,
                daily_reconciliation="passed",evidence_schema=EVIDENCE_SCHEMA,evidence_digest=digest)
