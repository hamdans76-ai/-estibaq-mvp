"""Revalidate one synthetic case from an independently attested replacement receipt."""
from datetime import timedelta
from pathlib import Path
from secrets import token_bytes
from tempfile import TemporaryDirectory
from quality_lab.core_alert_demo import example
from quality_lab.core_alert_review import review_escalation
from quality_lab.core_case_demo import _time
from quality_lab.core_case_store import empty_checkpoint
from quality_lab.core_linked_case_store import LinkedCaseStore


def run_rereview_demo(as_of):
    day=as_of-timedelta(days=1)
    l,r,scope=example(day)
    reg=dict(tenant="demo",roles={"source_registrar"},actor="demo-registrar")
    ori=dict(tenant="demo",roles={"source_verifier"},actor="demo-origin")
    sub=dict(tenant="demo",roles={"evidence_submitter"},actor="demo-submitter")
    rev=dict(tenant="demo",roles={"evidence_reviewer"},actor="demo-reviewer")
    an=dict(tenant="demo",roles={"analyst"},actor="demo-analyst")
    independent=dict(tenant="demo",roles={"analyst","case_evidence_reviewer"},actor="demo-case-evidence-reviewer")
    digest=review_escalation(l,r,scope,day,day,tenant="demo",roles={"analyst"},categories={"delivery_delay"})["evidence_digest"]
    keys=(token_bytes(32),token_bytes(32))
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/"rereview.sqlite"
        store=LinkedCaseStore(path,*keys)
        registry_id="demo-rereview"
        ident=(scope,"case-rereview","delivery_delay")
        h=empty_checkpoint()
        for i in (1,2):
            timestamp=_time(day,8)
            s=f"source-{i}"; e=f"evidence-{i}"
            h=store.sources.apply(scope,registry_id,h,"register",s,"internal_record",f"identity-{i}",now=timestamp,**reg)
            h=store.sources.apply(scope,registry_id,h,"attest",s,f"origin-{i}",now=timestamp,**ori)
            h=store.sources.apply(scope,registry_id,h,"submit",s,e,"weekly_manifest",digest,now=timestamp,**sub)
            h=store.sources.apply(scope,registry_id,h,"review",e,digest,"corroborated",f"review-{i}",now=timestamp,**rev)
        cp=store.apply_linked(*ident,empty_checkpoint(),registry_id,h,"open",l,r,day,evidence_id="evidence-1",now=_time(day,9),**an)
        h=store.sources.apply(scope,registry_id,h,"revoke","source-1","fixture-revocation",now=_time(day,10),**ori)
        before=store.impact(scope,registry_id,h,{ident[1]:("delivery_delay",cp,None)},**an)
        decision=store.re_review(*ident,cp,registry_id,h,1,"evidence-2",l,r,"fixture-re-review",now=_time(day,11),**independent)
        restored=LinkedCaseStore(path,*keys)
        after=restored.impact(scope,registry_id,h,{ident[1]:("delivery_delay",decision["checkpoint"],None)},**an)
        summary=restored.cases.summary(*ident,decision["checkpoint"],**an)
        return dict(before=before["requires_re_review"],after=after["requires_re_review"],
                    rate=decision["recalculated_rate"],state=summary["state"],
                    events=decision["checkpoint"][0],status=decision["status"],synthetic=True)
