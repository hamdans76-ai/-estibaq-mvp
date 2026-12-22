"""Revalidate one synthetic case from an independently attested replacement receipt."""
import json
import os
from datetime import timedelta
from dataclasses import replace
from pathlib import Path
from secrets import token_bytes
from tempfile import TemporaryDirectory
from quality_lab.core_alert_demo import example
from quality_lab.core_alert_review import review_escalation
from quality_lab.core_case_demo import _time
from quality_lab.core_case_store import empty_checkpoint
from quality_lab.core_linked_case_store import LinkedCaseStore


def run_rereview_demo(as_of, *, changed=False, disposition=None, recover=False):
    if recover and disposition!="qualifying":
        raise ValueError("recovery demo requires qualifying disposition")
    day=as_of-timedelta(days=1)
    l,r,scope=example(day)
    reg=dict(tenant="demo",roles={"source_registrar"},actor="demo-registrar")
    ori=dict(tenant="demo",roles={"source_verifier"},actor="demo-origin")
    sub=dict(tenant="demo",roles={"evidence_submitter"},actor="demo-submitter")
    rev=dict(tenant="demo",roles={"evidence_reviewer"},actor="demo-reviewer")
    an=dict(tenant="demo",roles={"analyst"},actor="demo-analyst")
    independent=dict(tenant="demo",roles={"analyst","case_evidence_reviewer"},actor="demo-case-evidence-reviewer")
    digest=review_escalation(l,r,scope,day,day,tenant="demo",roles={"analyst"},categories={"delivery_delay"})["evidence_digest"]
    if disposition not in (None,"qualifying","nonqualifying") or (disposition is not None and not changed):
        raise ValueError("invalid disposition demo")
    alternative=[replace(x,transactions=x.transactions*6) if x.day>=day-timedelta(days=7) else x for x in l] if changed else l
    if disposition=="qualifying":
        alternative=list(l)
        alternative[-1]=replace(l[-1],coverage_ref="corrected-fixture")
    alternative_digest=review_escalation(alternative,r,scope,day,day,tenant="demo",roles={"analyst"},categories={"delivery_delay"})["evidence_digest"]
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
            receipt_digest=digest if i==1 else alternative_digest
            h=store.sources.apply(scope,registry_id,h,"submit",s,e,"weekly_manifest",receipt_digest,now=timestamp,**sub)
            h=store.sources.apply(scope,registry_id,h,"review",e,receipt_digest,"corroborated",f"review-{i}",now=timestamp,**rev)
        cp=store.apply_linked(*ident,empty_checkpoint(),registry_id,h,"open",l,r,day,evidence_id="evidence-1",now=_time(day,9),**an)
        h=store.sources.apply(scope,registry_id,h,"revoke","source-1","fixture-revocation",now=_time(day,10),**ori)
        before=store.impact(scope,registry_id,h,{ident[1]:("delivery_delay",cp,None)},**an)
        decision=store.re_review(*ident,cp,registry_id,h,1,"evidence-2",alternative,r,"fixture-re-review",now=_time(day,11),**independent)
        if changed:
            cp=decision["checkpoint"]
            pending=store.impact(scope,registry_id,h,{ident[1]:("delivery_delay",cp,None)},**an)
            approved=store.approve_correction(*ident,cp,registry_id,h,2,alternative,r,"fixture-correction",
                now=_time(day,12),tenant="demo",roles={"analyst","case_correction_reviewer"},actor="demo-corrector")
            if disposition is not None:
                if recover:
                    base=approved["checkpoint"]
                    ticket=store.prepare_disposition(*ident,base,registry_id,h,3,alternative,r,"fixture-disposition",
                        successor_id="case-successor",now=_time(day,13),tenant="demo",
                        roles={"analyst","case_disposition_reviewer"},actor="demo-disposer")
                    journal=Path(tmp)/"pending.json"
                    with journal.open("w",encoding="utf-8") as handle:
                        json.dump(dict(ticket=ticket,base=base,registry=h),handle)
                        handle.flush()
                        os.fsync(handle.fileno())
                    intent=json.loads(journal.read_text())
                    auth=dict(successor_id="case-successor",tenant="demo",roles={"analyst","case_recovery"},actor="demo-recovery")
                    first=store.recover_disposition(*ident,tuple(intent["base"]),registry_id,tuple(intent["registry"]),intent["ticket"],**auth)
                    restored=LinkedCaseStore(path,*keys)
                    second=restored.recover_disposition(*ident,tuple(intent["base"]),registry_id,tuple(intent["registry"]),intent["ticket"],**auth)
                    projected=restored.impact(scope,registry_id,h,{ident[1]:("delivery_delay",second["checkpoint"],None),
                        "case-successor":("delivery_delay",second["successor_checkpoint"],None)},**an)
                    parent=next(c for c in projected["cases"] if c["case_id"]==ident[1])
                    return dict(first=first["status"],second=second["status"],parent_events=second["checkpoint"][0],
                                child_events=second["successor_checkpoint"][0],link_status=parent["dispositions"][0]["link_status"],
                                evidence_current=second["evidence_current"],synthetic=True)
                outcome=store.dispose_corrected_detection(*ident,approved["checkpoint"],registry_id,h,3,alternative,r,
                    "fixture-disposition",successor_id="case-successor" if disposition=="qualifying" else None,
                    now=_time(day,13),tenant="demo",roles={"analyst","case_disposition_reviewer"},actor="demo-disposer")
                inventory={ident[1]:("delivery_delay",outcome["checkpoint"],None)}
                if outcome["successor_checkpoint"]:
                    inventory["case-successor"]=("delivery_delay",outcome["successor_checkpoint"],None)
                restored=LinkedCaseStore(path,*keys)
                projected=restored.impact(scope,registry_id,h,inventory,**an)
                parent=next(c for c in projected["cases"] if c["case_id"]==ident[1])
                return dict(status=outcome["status"],historical_frozen=outcome["historical_case_frozen"],
                            new_cases=int(outcome["successor_checkpoint"] is not None),
                            link_status=parent["dispositions"][0]["link_status"],history=outcome["checkpoint"][0],
                            auto_action=False,synthetic=True)
            restored=LinkedCaseStore(path,*keys)
            after=restored.impact(scope,registry_id,h,{ident[1]:("delivery_delay",approved["checkpoint"],None)},**an)
            summary=restored.cases.summary(*ident,approved["checkpoint"],**an)
            return dict(status=approved["status"],historical_rate=summary["baseline_rate"],
                        corrected_rate=approved["corrected_rate"],qualifies=approved["corrected_qualifies"],
                        pending=pending["corrections_pending"],approved=after["correction_approved_cases"],
                        blocked=after["requires_re_review"],events=approved["checkpoint"][0],synthetic=True)
        restored=LinkedCaseStore(path,*keys)
        after=restored.impact(scope,registry_id,h,{ident[1]:("delivery_delay",decision["checkpoint"],None)},**an)
        summary=restored.cases.summary(*ident,decision["checkpoint"],**an)
        return dict(before=before["requires_re_review"],after=after["requires_re_review"],
                    rate=decision["recalculated_rate"],state=summary["state"],
                    events=decision["checkpoint"][0],status=decision["status"],synthetic=True)
