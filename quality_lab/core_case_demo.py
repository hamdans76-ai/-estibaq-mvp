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


def next_cycle_fixture(previous_ledger,previous_rows,implementation_day,*,count=3,transactions=100,missing=False):
    """Keep overlap from previous observation and fill later fabricated days."""
    if type(count) is not int or not 0<=count<=70 or type(transactions) is not int or transactions<1:
        raise ValueError("invalid fixture parameters")
    post_start=implementation_day+timedelta(days=1)
    prior=post_start-timedelta(days=7)
    end=post_start+timedelta(days=7)
    l=[x for x in previous_ledger if prior<=x.day<post_start]
    r=[x for x in previous_rows if prior<=datetime.fromisoformat(x["published_at"]).date()<post_start]
    known={x.day for x in l}
    scope=previous_ledger[0].scope
    for i in range(14):
        day=prior+timedelta(days=i)
        if day in known:
            continue
        daily_count=(count//7+int(i-7<count%7)) if day>=post_start else 0
        tag=day.isoformat()
        if not (missing and day==end-timedelta(days=1)):
            l.append(DailyEvidence(scope,day,"complete","cycle-cover-"+tag,(),transactions,daily_count,
                                   "cycle-transactions-"+tag,"cycle-complaints-"+tag))
        for j in range(daily_count):
            r.append(dict(scope=scope,tenant=scope.tenant,is_test=True,source_type=scope.channel,kind="complaint",
                source_id=f"cycle-{tag}-{j}",category="delivery_delay",author_token=f"cycle-token-{tag}-{j}",
                published_at=_time(day,12).isoformat()))
    return l,r,end


def example_repeated_timeline(as_of,*,second_count=3,second_transactions=100,missing=False):
    """Two-cycle fixture; the second result must beat both comparison rates."""
    detection_day=as_of-timedelta(days=20)
    l,r,scope=example(detection_day)
    case=CaseTimeline(scope,"demo-case-repeat","delivery_delay",token_bytes(32))
    an=dict(tenant="demo",roles={"analyst"},actor="demo-analyst")
    owner=dict(tenant="demo",roles={"case_owner"},actor="demo-owner")
    verifier=dict(tenant="demo",roles={"analyst","case_verifier"},actor="demo-verifier")
    reviewer=dict(tenant="demo",roles={"case_reviewer"},actor="demo-reviewer")
    cp=case.open(l,r,detection_day,now=_time(detection_day,9),checkpoint=case.checkpoint(),**an)
    cp=case.acknowledge(now=_time(detection_day,11),checkpoint=cp,**an)
    cp=case.assign("demo-owner","fixture-action-1",now=_time(detection_day,13),checkpoint=cp,**an)
    cp=case.implement("fixture-implementation-1",now=_time(detection_day+timedelta(days=1),13),checkpoint=cp,**owner)
    l,r,end=followup_fixture(detection_day,kind="increase")
    cp=case.measure(l,r,now=_time(end,9),checkpoint=cp,**verifier)
    cp=case.reassign("demo-owner","fixture-action-2","fixture-revision-2",now=_time(end,11),checkpoint=cp,**an)
    implemented=end+timedelta(days=1)
    cp=case.implement("fixture-implementation-2",now=_time(implemented,11),checkpoint=cp,**owner)
    l,r,end=next_cycle_fixture(l,r,implemented,count=second_count,transactions=second_transactions,missing=missing)
    cp=case.measure(l,r,now=_time(end,9),checkpoint=cp,**verifier)
    if case.summary(checkpoint=cp,**an)["state"]=="measured":
        cp=case.close("fixture-decision-2",now=_time(end,11),checkpoint=cp,**reviewer)
    return case.summary(checkpoint=cp,**an)
