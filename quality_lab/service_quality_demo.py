"""Run: python -m quality_lab.service_quality_demo (synthetic data only)."""
from datetime import date, datetime, timedelta, timezone
from dataclasses import asdict
import json
from quality_lab.service_quality import *

def demo():
    scope=Scope("demo","delivery","all")
    before=Snapshot(scope,date(2026,11,1),date(2026,11,15),
                    {k:(80,100) for k in WEIGHTS},True)
    after=Snapshot(scope,date(2026,11,15),date(2026,11,29),
                   {k:(90 if k=="on_time_resolution" else 80,100) for k in WEIGHTS},True)
    decline=Snapshot(scope,date(2026,11,15),date(2026,11,29),
                     {k:(65,100) for k in WEIGHTS},True)
    now=datetime(2026,11,29,12,tzinfo=timezone.utc)
    days=[(now.date()-timedelta(days=i)).isoformat() for i in range(30)]
    complaints=[dict(scope=scope,is_test=True,category="delivery",author_token=str(i),
                     sentiment="negative",published_at=(now-timedelta(hours=1 if i<5 else 25)).isoformat(),
                     source_type="x",urgency_score=9,evidence_status="verified")
                for i in range(8)]
    suggestions=[dict(scope=scope,is_test=True,kind="suggestion",category="pickup",
                      author_token=str(i),source_type="qr" if i%2 else "survey",
                      published_at=now.isoformat()) for i in range(3)]
    case=Improvement(scope,"demo-01","operations","on_time_resolution",
                     "review response workflow",date(2026,11,16))
    case=implement(case,date(2026,11,15))
    case,effect=verify(case,before,after)
    return {"synthetic":True,"before":measure(before),"after":measure(after),
            "decline":compare(before,decline),"alerts":signals(scope,complaints,Coverage(scope,tuple(days)),now),
            "opportunities":opportunities(scope,suggestions,now,{"pickup"}),
            "improvement":effect}

if __name__=="__main__":
    print(json.dumps(demo(),ensure_ascii=False,indent=2))
