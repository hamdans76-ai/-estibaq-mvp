"""Offline synthetic policy comparison; no production alerts.
Rows contain scope, interval start/end, availability, reference exposure/count,
current exposure/count, and externally reviewed critical flag.
Reference comparability and independence are caller assumptions.
"""
from quality_lab.adaptive_rate_evidence import rate_evidence
from quality_lab.competitive_lead_time import confirm_signals

def replay_adaptive_confirmation(rows, *, alpha, min_rate_delta, max_gap):
    if not 0 < alpha < 1 or not 0 < min_rate_delta < float("inf"):
        raise ValueError("invalid exploratory policy")
    signals = []
    evidence = []
    for key,start,end,available,bn,bc,an,ac,critical in rows:
        r = rate_evidence(bn,bc,an,ac)
        qualifies = (r["increase_p"] is not None
                     and r["increase_p"] <= alpha
                     and r["after_rate"] - r["before_rate"] >= min_rate_delta)
        signals.append((key,start,end,available,qualifies,critical))
        evidence.append(dict(scope=key,available_at=available,
                             evidence=r,qualifies=qualifies))
    states = confirm_signals(signals,max_gap=max_gap)
    return dict(states=states,evidence=evidence,
                synthetic=True,release_authorized=False)
