"""Offline ESQI experimental module: no network, storage, AI or production access."""
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from qeu_monitoring import patterns, historical_alerts

VERSION = "ESQI-lab-0.1"
WEIGHTS = {"csat":25, "on_time_resolution":20, "successful_service":20,
           "no_repeat_issue":15, "stable_service":10, "easy_service":10}
MIN_N = 20  # exploratory floor, not a statistical guarantee

@dataclass(frozen=True)
class Scope:
    tenant: str
    service: str
    channel: str

@dataclass(frozen=True)
class Snapshot:
    scope: Scope
    start: date
    end: date  # exclusive; completed periods only
    counts: dict  # dimension: (favourable, eligible)
    coverage_confirmed: bool
    synthetic: bool = True

def measure(s):
    if s.synthetic is not True:
        raise ValueError("Lab accepts synthetic data only")
    if not all(isinstance(x,str) and x.strip() for x in
               (s.scope.tenant,s.scope.service,s.scope.channel)):
        raise ValueError("scope incomplete")
    if s.start >= s.end:
        raise ValueError("invalid interval")
    if set(s.counts)-WEIGHTS.keys():
        raise ValueError("unknown dimension")
    rows = {}
    for key,w in WEIGHTS.items():
        pair = s.counts.get(key)
        if pair is None:
            rows[key] = {"weight":w,"status":"missing","rate":None}
            continue
        a,n = pair
        if type(a) is not int or type(n) is not int or not 0 <= a <= n:
            raise ValueError("invalid counts")
        rate = 100*a/n if n else None
        rows[key] = {"weight":w,"favourable":a,"eligible":n,
                     "rate":round(rate,2) if n else None,
                     "status":"ready" if n>=MIN_N else "small_sample"}
    ready = sum(r["weight"] for r in rows.values() if r["status"]=="ready")
    score = (round(sum(100*s.counts[k][0]/s.counts[k][1]*w/100
                       for k,w in WEIGHTS.items()),2)
             if s.coverage_confirmed is True and ready==100 else None)
    return {"version":VERSION,"synthetic":True,"score":score,
            "ready_weight":ready,"coverage_confirmed":s.coverage_confirmed,
            "dimensions":rows}

def compare(before,after):
    a,b = measure(before),measure(after)
    if (before.scope != after.scope or before.end > after.start or
        before.end-before.start != after.end-after.start):
        raise ValueError("periods not comparable")
    if a["score"] is None or b["score"] is None:
        return {"delta":None,"level":"insufficient_data"}
    delta = round(b["score"]-a["score"],2)
    # Exploratory change signals, not statistical predictions or red incidents.
    level = "orange" if delta<=-10 else "yellow" if delta<=-5 else "none"
    return {"delta":delta,"level":level}

@dataclass(frozen=True)
class Coverage:
    scope: Scope
    days: tuple
    synthetic: bool = True

def signals(scope, rows, coverage, now):
    """Reuse audited Qeu alert rules, filtering scope and test flag first."""
    if now.tzinfo is None:
        raise ValueError("timezone required")
    covered_days = coverage.days if (coverage.scope==scope and coverage.synthetic is True) else ()
    selected = [r for r in rows if r.get("scope")==scope and r.get("is_test") is True]
    return {"patterns":patterns(selected,now),
            "historical":historical_alerts(selected,covered_days,now),
            "coverage_complete":{(now.astimezone(timezone.utc).date()-timedelta(days=i)).isoformat()
                                 for i in range(30)}.issubset(set(covered_days))}

def opportunities(scope,rows,now,allowed_categories):
    """Hypotheses from structured, independently tokenized suggestion fixtures."""
    if now.tzinfo is None:
        raise ValueError("timezone required")
    groups={}
    for r in rows:
        category,token,source=r.get("category"),r.get("author_token"),r.get("source_type")
        if (r.get("scope")!=scope or r.get("is_test") is not True or
            r.get("kind")!="suggestion" or category not in allowed_categories or
            not isinstance(token,str) or not token.strip() or
            source not in {"survey","qr","support","x","tiktok"}):
            continue
        try:
            stamp=datetime.fromisoformat(r["published_at"].replace("Z","+00:00"))
            if stamp.tzinfo is None or not now-timedelta(days=30)<=stamp<=now:
                continue
        except (KeyError,ValueError,TypeError,AttributeError):
            continue
        group=groups.setdefault(category,{"authors":set(),"channels":set()})
        group["authors"].add(token)
        group["channels"].add(source)
    return [{"category":k,"independent_tokens":len(g["authors"]),
             "channels":len(g["channels"]),"status":"hypothesis_requires_validation"}
            for k,g in sorted(groups.items()) if len(g["authors"])>=3 and len(g["channels"])>=2]

@dataclass(frozen=True)
class Improvement:
    scope: Scope
    case_id: str
    owner_role: str
    metric: str
    action: str
    deadline: date
    status: str = "assigned"
    implemented_on: date|None = None

def implement(case,when):
    if case.status!="assigned" or not all(x.strip() for x in
            (case.case_id,case.owner_role,case.action)) or case.metric not in WEIGHTS:
        raise ValueError("invalid action")
    return replace(case,status="implemented",implemented_on=when)

def verify(case,before,after):
    if case.status!="implemented" or case.implemented_on is None:
        raise ValueError("action not implemented")
    if case.scope!=before.scope or case.scope!=after.scope:
        raise ValueError("scope mismatch")
    if before.end>case.implemented_on or after.start<case.implemented_on:
        raise ValueError("measurement overlaps intervention")
    compare(before,after)
    a,b=measure(before),measure(after)
    if a["score"] is None or b["score"] is None:
        return case,{"status":"insufficient_data","delta":None}
    pre=a["dimensions"][case.metric]["rate"]
    post=b["dimensions"][case.metric]["rate"]
    delta=round(post-pre,2)
    status="observed_improvement" if delta>0 else "no_improvement"
    return replace(case,status=status),{"status":status,"delta":delta,
                                        "causality_established":False,
                                        "implemented_late":case.implemented_on>case.deadline}
