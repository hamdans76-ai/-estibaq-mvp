"""Fabricated timeline, never sends external actions or performs human review."""
from datetime import datetime, time, timedelta, timezone
from secrets import token_bytes
from quality_lab.core_alert_demo import example
from quality_lab.core_case_timeline import CaseTimeline
from quality_lab.core_coverage_ledger import DailyEvidence


def _time(day,hour):
    return datetime.combine(day,time(hour),timezone.utc)


def followup_fixture(detection_day,*,kind="decrease"):
    if kind not in {"decrease","increase","unchanged","missing"}:
        raise ValueError("unknown fixture")
    original_ledger,original_rows,scope=example(detection_day)
    prior=detection_day-timedelta(days=5)
    post_start=detection_day+timedelta(days=2)
    l=[x for x in original_ledger if x.day>=prior]
    r=[x for x in original_rows if datetime.fromisoformat(x["published_at"]).date()>=prior]
    # The overlapping five days retain the actual screening records.
    for i in range(5,14):
        day=prior+timedelta(days=i)
        if day<post_start:
            count=0
        elif kind=="increase":
            count=2 if i in (7,9,11,12,13) else 0
        elif kind=="unchanged":
            count=2 if i in (7,9,11,13) else 0
        else:
            count=1 if i in (7,13) else 0
        if kind!="missing" or i!=13:
            l.append(DailyEvidence(scope,day,"complete",f"case-coverage-{i}",(),100,count,
                                   f"case-transactions-{i}",f"case-complaints-{i}"))
        for j in range(count):
            r.append(dict(scope=scope,tenant="demo",is_test=True,source_type="support",kind="complaint",
                source_id=f"post-{i}-{j}",category="delivery_delay",author_token=f"post-token-{i}-{j}",
                published_at=_time(day,12).isoformat()))
    return l,r,post_start+timedelta(days=7)


def example_timeline(as_of,*,complete=True,followup="decrease"):
    detection_day=as_of-timedelta(days=10)
    ledger,rows,scope=example(detection_day,complete=complete)
    timeline=CaseTimeline(scope,"demo-case-1","delivery_delay",token_bytes(32))
    common={"tenant":"demo"}
    analyst={"roles":{"analyst"},"actor":"demo-analyst",**common}
    try:
        cp=timeline.open(ledger,rows,detection_day,now=_time(detection_day,9),checkpoint=timeline.checkpoint(),**analyst)
    except ValueError as error:
        if not complete and str(error)=="no evidence-linked review candidate":
            return {"state":"screening_blocked","synthetic":True,"auto_action":False}
        raise
    cp=timeline.acknowledge(now=_time(detection_day,11),checkpoint=cp,**analyst)
    cp=timeline.assign("demo-owner","review-delivery-process",now=_time(detection_day,13),checkpoint=cp,**analyst)
    implemented=detection_day+timedelta(days=1)
    cp=timeline.implement("fixture-implementation-1",tenant="demo",roles={"case_owner"},actor="demo-owner",
                          now=_time(implemented,13),checkpoint=cp)
    l,r,post_end=followup_fixture(detection_day,kind=followup)
    cp=timeline.measure(l,r,tenant="demo",roles={"analyst","case_verifier"},actor="demo-verifier",
                  now=_time(post_end,9),checkpoint=cp)
    summary=timeline.summary(checkpoint=cp,**analyst)
    if summary["state"]=="measured":
        cp=timeline.close("fixture-review-decision",tenant="demo",roles={"case_reviewer"},actor="demo-closer",
                          now=_time(post_end,11),checkpoint=cp)
    return timeline.summary(checkpoint=cp,**analyst)
