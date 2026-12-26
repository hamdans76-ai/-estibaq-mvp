"""Illustrative policy comparison, not independent validation."""
from quality_lab.adaptive_confirmation import replay_adaptive_confirmation
from quality_lab.competitive_lead_time import replay_snapshots, evaluate

def benchmark():
    rows = [
        ("gradual",10,20,20,10000,100,10000,200,False),
        ("gradual",20,30,30,10000,100,10000,200,False),
        ("volume",10,20,20,1000,10,10000,100,False),
        ("sparse",10,20,20,100,1,100,3,False),
        ("urgent",20,30,30,100,0,100,1,True),
        ("transient",10,20,20,10000,100,10000,200,False),
    ]
    truth = [("gradual",40),("urgent",35)]
    fixed = replay_snapshots([(k,e,a,n,c) for k,s,e,a,bn,bc,n,c,critical in rows],
                             start=0,end=100)
    adaptive = replay_adaptive_confirmation(rows,alpha=.05,min_rate_delta=5,max_gap=10)
    urgent = [(k,a) for k,s,e,a,bn,bc,n,c,critical in rows if critical]
    alerts = [(s["scope"],s["available_at"]) for s in adaptive["states"]
              if s["state"] in ("alert_review","urgent_review")]
    policies = {"count":fixed["baseline"]+urgent,
                "rate":fixed["candidate"]+urgent,"adaptive":alerts}
    return dict(metrics={k:evaluate(truth,v,0,100,30) for k,v in policies.items()},
                synthetic=True,superiority_established=False,release_authorized=False)


def failure_cases():
    """Adversarial fixtures expose missed crises and reference mismatch."""
    cases = {
        "sudden_noncritical": ([("a",10,20,20,10000,100,10000,300,False)], [("a",25)]),
        "sparse_real_crisis": ([("a",10,20,20,100,1,100,3,False),
                                ("a",20,30,30,100,1,100,3,False)], [("a",40)]),
        "seasonal_reference_mismatch": ([("a",10,20,20,10000,100,10000,300,False),
                                          ("a",20,30,30,10000,100,10000,300,False)], []),
        "late_data": ([("a",10,20,45,10000,100,10000,300,False),
                       ("a",20,30,50,10000,100,10000,300,False)], [("a",40)]),
    }
    out = {}
    for name,(rows,truth) in cases.items():
        result = replay_adaptive_confirmation(rows,alpha=.05,min_rate_delta=5,max_gap=10)
        alerts = [(s["scope"],s["available_at"]) for s in result["states"]
                  if s["state"] in ("alert_review","urgent_review")]
        out[name] = evaluate(truth,alerts,0,100,20)
    return out
