"""Fabricated provenance gate demonstration: no live source or actual human review."""
from datetime import datetime,time,timezone
from secrets import token_bytes
from quality_lab.core_alert_demo import example
from quality_lab.core_alert_review import review_escalation
from quality_lab.core_source_registry import SourceRegistry,artifact_digest,review_with_provenance,learning_review_gate


def run_source_demo(day):
    l,r,scope=example(day)
    now=datetime.combine(day,time(12),timezone.utc)
    registry=SourceRegistry(scope,"demo-provenance",token_bytes(32))
    reg=dict(tenant="demo",roles={"source_registrar"},actor="demo-registrar",now=now)
    origin=dict(tenant="demo",roles={"source_verifier"},actor="demo-origin",now=now)
    submit=dict(tenant="demo",roles={"evidence_submitter"},actor="demo-submitter",now=now)
    reviewer=dict(tenant="demo",roles={"evidence_reviewer"},actor="demo-reviewer",now=now)
    analyst=dict(tenant="demo",roles={"analyst"},actor="demo-analyst")
    cp=registry.register("social-demo","public_social","fixture-identity",checkpoint=registry.checkpoint(),**reg)
    cp=registry.submit("social-demo","claim-1","claim",artifact_digest(b"fabricated claim"),checkpoint=cp,**submit)
    claim=registry.receipt("claim-1",checkpoint=cp,**analyst)
    cp=registry.attest("social-demo","fixture-origin-check",checkpoint=cp,**origin)
    identity_only=registry.receipt("claim-1",checkpoint=cp,**analyst)
    cp=registry.register("internal-demo","internal_record","fixture-internal",checkpoint=cp,**reg)
    cp=registry.attest("internal-demo","fixture-internal-origin",checkpoint=cp,**origin)
    digest=review_escalation(l,r,scope,day,day,tenant="demo",roles={"analyst"},categories={"delivery_delay"})["evidence_digest"]
    cp=registry.submit("internal-demo","manifest-1","weekly_manifest",digest,checkpoint=cp,**submit)
    pending=review_with_provenance(l,r,scope,day,day,registry,"manifest-1",cp,categories={"delivery_delay"},**analyst)
    cp=registry.review("manifest-1",digest,"corroborated","fixture-review",checkpoint=cp,**reviewer)
    approved=review_with_provenance(l,r,scope,day,day,registry,"manifest-1",cp,categories={"delivery_delay"},**analyst)
    content=b"fabricated label artifact"
    cp=registry.submit("internal-demo","label-1","learning_label",artifact_digest(content),checkpoint=cp,**submit)
    cp=registry.review("label-1",artifact_digest(content),"corroborated","fixture-label-review",
                       rights_ref="fixture-rights",checkpoint=cp,**reviewer)
    label=learning_review_gate(registry,"label-1",content,cp,**analyst)
    cp=registry.revoke("internal-demo","fixture-revocation",checkpoint=cp,**origin)
    revoked=review_with_provenance(l,r,scope,day,day,registry,"manifest-1",cp,categories={"delivery_delay"},**analyst)
    return dict(claim=claim["state"],identity_only=identity_only["state"],pending=pending["status"],
                approved=approved["status"],candidates=len(approved["review_candidates"]),
                revoked=revoked["status"],learning=label["status"],training_approved=label["training_approved"],
                synthetic=True)
