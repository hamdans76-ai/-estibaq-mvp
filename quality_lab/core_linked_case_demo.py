"""SQLite roundtrip with two fabricated cases and selective source revocation."""
from datetime import datetime,time,timezone,timedelta
from pathlib import Path
from secrets import token_bytes
from tempfile import TemporaryDirectory
from quality_lab.core_alert_demo import example
from quality_lab.core_alert_review import review_escalation
from quality_lab.core_case_store import empty_checkpoint
from quality_lab.core_linked_case_store import LinkedCaseStore


def run_linked_demo(as_of):
    day=as_of-timedelta(days=1)
    l,r,scope=example(day)
    now=datetime.combine(day,time(12),timezone.utc)
    tenant="demo"
    reg=dict(tenant=tenant,roles={"source_registrar"},actor="demo-registrar",now=now)
    ori=dict(tenant=tenant,roles={"source_verifier"},actor="demo-origin",now=now)
    sub=dict(tenant=tenant,roles={"evidence_submitter"},actor="demo-submitter",now=now)
    rev=dict(tenant=tenant,roles={"evidence_reviewer"},actor="demo-reviewer",now=now)
    an=dict(tenant=tenant,roles={"analyst"},actor="demo-analyst")
    digest=review_escalation(l,r,scope,day,day,tenant=tenant,roles={"analyst"},categories={"delivery_delay"})["evidence_digest"]
    case_key,source_key=token_bytes(32),token_bytes(32)
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/"linked.sqlite"
        store=LinkedCaseStore(path,case_key,source_key)
        registry_id="demo-sources"
        h=empty_checkpoint()
        inventory={}
        for i in (1,2):
            source=f"source-{i}"; receipt=f"receipt-{i}"; case_id=f"case-{i}"
            h=store.sources.apply(scope,registry_id,h,"register",source,"internal_record",f"identity-{i}",**reg)
            h=store.sources.apply(scope,registry_id,h,"attest",source,f"origin-{i}",**ori)
            h=store.sources.apply(scope,registry_id,h,"submit",source,receipt,"weekly_manifest",digest,**sub)
            h=store.sources.apply(scope,registry_id,h,"review",receipt,digest,"corroborated",f"review-{i}",**rev)
            cp=store.apply_linked(scope,case_id,"delivery_delay",empty_checkpoint(),registry_id,h,
                                    "open",l,r,day,evidence_id=receipt,now=now,**an)
            inventory[case_id]=("delivery_delay",cp,None)
        before=store.impact(scope,registry_id,h,inventory,**an)
        h=store.sources.apply(scope,registry_id,h,"revoke","source-1","fixture-revocation",**ori)
        reopened=LinkedCaseStore(path,case_key,source_key)
        after=reopened.impact(scope,registry_id,h,inventory,**an)
        return dict(before=before["requires_re_review"],after=after["requires_re_review"],
                    inspected=after["inspected"],case_states=[x["state"] for x in after["cases"]],
                    restored=True,synthetic=True)
