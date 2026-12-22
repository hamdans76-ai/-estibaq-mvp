"""Fabricated review cases. No real data or model inference."""
from datetime import datetime, time, timedelta, timezone
from quality_lab.core_alert_review import review_escalation
from quality_lab.core_coverage_ledger import DailyEvidence
from quality_lab.service_quality import Scope


def example(end,kind="spread",*,complete=True):
    scope=Scope("demo","delivery","support")
    prev=end-timedelta(days=14)
    ledger=[]; complaints=[]
    for i in range(14):
        day=prev+timedelta(days=i)
        if i<7:
            n=100
            count=1 if i in (0,3) else 0
        else:
            n=100 if kind!="volume" else 600
            count=(2 if i in (7,9,11,13) else 0) if kind!="single_day" else (8 if i==7 else 0)
        if complete or i!=13:
            ledger.append(DailyEvidence(scope,day,"complete",f"coverage-{i}",(),
                                        n,count,f"transactions-{i}",f"complaints-{i}"))
        for j in range(count):
            complaints.append(dict(scope=scope,tenant="demo",is_test=True,kind="complaint",
                source_type="support",source_id=f"complaint-{i}-{j}",category="delivery_delay",
                published_at=datetime.combine(day,time(12),timezone.utc).isoformat(),
                author_token="same-token" if kind=="single_token" and i>=7 else f"token-{i}-{j}"))
    return ledger,complaints,scope


def run_example(end,kind="spread",*,complete=True):
    ledger,complaints,scope=example(end,kind,complete=complete)
    return review_escalation(ledger,complaints,scope,end,end,tenant="demo",roles={"analyst"},
                             categories={"delivery_delay"})
