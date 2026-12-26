"""Offline evaluation only. Event IDs must be independently adjudicated.
All times are integer UTC epoch seconds. One earliest alert per event.
No causal or production claim; only fully observed windows are eligible.
"""
from statistics import median

def evaluate(events, alerts, start, end, horizon):
    if any(type(x) is not int for x in (start,end,horizon)) or horizon <= 0 or end-start <= horizon:
        raise ValueError("invalid observation window")
    def index(rows):
        out={}
        for key,t in rows:
            if not isinstance(key,str) or not key or type(t) is not int or not start <= t <= end:
                raise ValueError("invalid record")
            if key in out:
                raise ValueError("duplicate event identifier")
            out[key]=t
        return out
    truth=index(events)
    first={}
    for key,t in alerts:
        if not isinstance(key,str) or not key or type(t) is not int or not start <= t <= end:
            raise ValueError("invalid alert")
        first[key]=min(t,first.get(key,t))
    eligible={k:t for k,t in truth.items() if start+horizon <= t <= end}
    leads=[]
    for k,t in eligible.items():
        a=first.get(k)
        if a is not None and 0 < t-a <= horizon:
            leads.append(t-a)
    false=0
    censored=0
    late_or_outside=0
    for k,a in first.items():
        if k in truth:
            if k not in eligible:
                censored+=1
            elif not 0 < truth[k]-a <= horizon:
                late_or_outside+=1
        elif a+horizon <= end:
            false+=1
        else:
            censored+=1
    tp=len(leads)
    denominator=tp+false+late_or_outside
    return dict(eligible_events=len(eligible),early_detected=tp,missed=len(eligible)-tp,
                false_event_alerts=false,late_or_outside=late_or_outside,censored_alerts=censored,
                median_lead_seconds=median(leads) if leads else None,
                early_precision=tp/denominator if denominator else None,
                early_recall=tp/len(eligible) if eligible else None,
                release_authorized=False)


def compare(events, candidate_alerts, baseline_alerts, start, end, horizon):
    """Paired offline comparison on identical adjudicated events and window.
    Inputs must be generated without future information; this function cannot
    establish that provenance. No production or superiority claim.
    """
    truth = tuple(events)
    candidate = evaluate(truth, candidate_alerts, start, end, horizon)
    baseline = evaluate(truth, baseline_alerts, start, end, horizon)
    def delta(key):
        a, b = candidate[key], baseline[key]
        return None if a is None or b is None else a - b
    return dict(candidate=candidate, baseline=baseline,
                recall_delta=delta("early_recall"),
                precision_delta=delta("early_precision"),
                false_event_alert_delta=delta("false_event_alerts"),
                median_lead_delta_seconds=delta("median_lead_seconds"),
                lead_delta_is_paired=False,
                superiority_established=False, release_authorized=False)


def replay_snapshots(rows, *, start, end, min_transactions=100,
                     min_complaints=3, baseline_count=10, rate_threshold=20):
    """Synthetic fixed-policy replay; not the deployed risk engine.
    Rows: (episode_id, observed_at, available_at, transactions, complaints).
    Counts are complete interval aggregates supplied by the caller.
    Episode labels are evaluation fixtures, not independently verified truth.
    """
    values = (start, end, min_transactions, min_complaints,
              baseline_count, rate_threshold)
    if any(type(v) is not int for v in values) or start >= end or min(values[2:]) <= 0:
        raise ValueError("invalid replay policy")
    candidate, baseline, abstentions = [], [], 0
    seen = set()
    for key, observed, available, n, c in sorted(rows, key=lambda r: r[2]):
        if (not isinstance(key, str) or not key
                or any(type(v) is not int for v in (observed, available, n, c))
                or not start <= observed <= available <= end or min(n, c) < 0
                or (key, observed) in seen):
            raise ValueError("invalid or duplicate snapshot")
        seen.add((key, observed))
        if c >= baseline_count:
            baseline.append((key, available))
        if n < min_transactions:
            abstentions += 1
        elif c >= min_complaints and 1000*c >= rate_threshold*n:
            candidate.append((key, available))
    return dict(candidate=candidate, baseline=baseline, abstentions=abstentions,
                synthetic=True, release_authorized=False)


def replay_cases():
    """Fixed illustrative cases, not a representative or held-out benchmark."""
    cases = (
        ("gradual", [("a",20,20,200,2),("a",30,35,150,4),("a",40,45,200,10)], [("a",50)]),
        ("sudden", [("a",30,30,200,12)], [("a",40)]),
        ("volume_growth", [("x",20,20,2000,10)], []),
        ("sparse", [("x",20,20,10,3)], []),
        ("false_rate_signal", [("x",20,20,100,4)], []),
        ("late_availability", [("a",30,55,150,4)], [("a",50)]),
        ("seasonal_proxy", [("x",20,20,1000,10),("x",40,40,2000,20)], []),
    )
    out = {}
    for name, rows, events in cases:
        r = replay_snapshots(rows,start=0,end=100)
        out[name] = dict(metrics=compare(events,r["candidate"],r["baseline"],0,100,20),
                         abstentions=r["abstentions"],synthetic=True)
    return out


def confirm_signals(rows, *, max_gap=86400):
    """Offline candidate. Rows: scope, interval_start, interval_end,
    available_at, qualifies, critical. Nonoverlapping intervals only.
    Critical flags are supplied by an upstream reviewer, not inferred here.
    Outputs review requests, never automatic crisis declarations.
    """
    if type(max_gap) is not int or max_gap <= 0:
        raise ValueError("invalid gap")
    rows = list(rows)
    for key, start, end, available, qualifies, critical in rows:
        if (not isinstance(key, str) or not key
                or any(type(v) is not int for v in (start, end, available))
                or not start < end <= available
                or type(qualifies) is not bool or type(critical) is not bool):
            raise ValueError("invalid signal")
    previous = {}
    output = []
    for key, start, end, available, qualifies, critical in sorted(rows, key=lambda r: (r[3], r[1])):
        prior = previous.get(key)
        if prior and start < prior[0]:
            raise ValueError("overlapping or out-of-order interval")
        confirmed = bool(prior and prior[1] and qualifies and start-prior[0] <= max_gap)
        state = "urgent_review" if critical else "alert_review" if confirmed else "watch" if qualifies else "radar"
        output.append(dict(scope=key, available_at=available, state=state,
                           release_authorized=False))
        previous[key] = (end, qualifies)
    return output
