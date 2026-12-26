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
