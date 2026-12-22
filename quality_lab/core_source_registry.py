"""Lab provenance ledger. Authenticated identity and truth checks remain external.

Track explicit attestations, not probabilistic trust scores. No network, raw
content retention, automatic alerts, training, or actual human review.
"""
from datetime import datetime,timezone
from hashlib import sha256
from quality_lab.core_audit_chain import AuditChain
from quality_lab.service_quality import Scope
from quality_lab.core_alert_review import review_escalation

KINDS=frozenset({"internal_record","official_publication","public_social","survey","research"})
ARTIFACTS=frozenset({"claim","weekly_manifest","learning_label"})
OUTCOMES=frozenset({"corroborated","contradicted","insufficient"})
MAX_EVENTS=1000


def _token(x):
    return isinstance(x,str) and 0<len(x)<=200 and x==x.strip()


def _digest(x):
    return isinstance(x,str) and len(x)==64 and all(c in "0123456789abcdef" for c in x)


def artifact_digest(content):
    if not isinstance(content,bytes) or not 0<len(content)<=2_000_000:
        raise ValueError("invalid lab artifact bytes")
    return sha256(content).hexdigest()


class SourceRegistry:
    def __init__(self,scope,registry_id,key):
        if not isinstance(scope,Scope) or not all(_token(x) for x in (scope.tenant,scope.service,scope.channel,registry_id)):
            raise ValueError("invalid registry scope")
        self.scope=scope
        self.registry_id=registry_id
        self._chain=AuditChain(key)

    def checkpoint(self):
        return self._chain.checkpoint()

    def _auth(self,tenant,roles,actor,role):
        if tenant!=self.scope.tenant or not isinstance(roles,(set,frozenset)) or role not in roles or not _token(actor):
            raise PermissionError("registry role/scope denied")

    def _context(self):
        return [self.scope.tenant,self.scope.service,self.scope.channel]

    def _events(self,checkpoint):
        if not self._chain.verify(checkpoint):
            raise ValueError("registry checkpoint mismatch")
        events=[entry["event"] for entry in self._chain.entries]
        if any(e.get("registry_id")!=self.registry_id or e.get("scope")!=self._context()
               or e.get("synthetic") is not True for e in events):
            raise ValueError("registry context mismatch")
        return events

    def _append(self,events,actor,now,event_type,**data):
        if len(events)>=MAX_EVENTS:
            raise ValueError("registry event limit")
        if not isinstance(now,datetime) or now.utcoffset() is None:
            raise ValueError("aware timestamp required")
        now=now.astimezone(timezone.utc)
        if events and now<datetime.fromisoformat(events[-1]["at"]):
            raise ValueError("non-monotonic registry time")
        self._chain.append(dict(registry_id=self.registry_id,scope=self._context(),actor=actor,
                                at=now.isoformat(),event=event_type,synthetic=True,**data))
        return self.checkpoint()

    @staticmethod
    def _source(events,source_id):
        source=next((e for e in events if e["event"]=="source_registered" and e["source_id"]==source_id),None)
        if source is None:
            raise ValueError("unknown source")
        origin=next((e for e in events if e["event"]=="origin_attested" and e["source_id"]==source_id),None)
        revoked=any(e["event"]=="source_revoked" and e["source_id"]==source_id for e in events)
        return source,origin,revoked

    @staticmethod
    def _evidence(events,evidence_id):
        submitted=next((e for e in events if e["event"]=="evidence_submitted" and e["evidence_id"]==evidence_id),None)
        if submitted is None:
            raise ValueError("unknown evidence")
        reviewed=next((e for e in events if e["event"]=="evidence_reviewed" and e["evidence_id"]==evidence_id),None)
        withdrawn=any(e["event"]=="evidence_withdrawn" and e["evidence_id"]==evidence_id for e in events)
        return submitted,reviewed,withdrawn

    def register(self,source_id,kind,identity_ref,*,tenant,roles,actor,now,checkpoint):
        self._auth(tenant,roles,actor,"source_registrar")
        events=self._events(checkpoint)
        if not _token(source_id) or not _token(identity_ref) or not _token(kind) or kind not in KINDS:
            raise ValueError("invalid source metadata")
        if any(e["event"]=="source_registered" and e["source_id"]==source_id for e in events):
            raise ValueError("source already registered")
        return self._append(events,actor,now,"source_registered",source_id=source_id,kind=kind,identity_ref=identity_ref)

    def attest(self,source_id,verification_ref,*,tenant,roles,actor,now,checkpoint):
        self._auth(tenant,roles,actor,"source_verifier")
        events=self._events(checkpoint)
        source,origin,revoked=self._source(events,source_id)
        if revoked or origin or not _token(verification_ref):
            raise ValueError("origin attestation unavailable")
        if actor==source["actor"]:
            raise PermissionError("source registrar cannot attest own origin")
        return self._append(events,actor,now,"origin_attested",source_id=source_id,verification_ref=verification_ref)

    def revoke(self,source_id,reason_ref,*,tenant,roles,actor,now,checkpoint):
        self._auth(tenant,roles,actor,"source_verifier")
        events=self._events(checkpoint)
        source,_,revoked=self._source(events,source_id)
        if revoked or not _token(reason_ref):
            raise ValueError("invalid source revocation")
        if actor==source["actor"]:
            raise PermissionError("separate revocation verifier required")
        return self._append(events,actor,now,"source_revoked",source_id=source_id,reason_ref=reason_ref)

    def submit(self,source_id,evidence_id,artifact_kind,digest,*,tenant,roles,actor,now,checkpoint):
        self._auth(tenant,roles,actor,"evidence_submitter")
        events=self._events(checkpoint)
        _,_,revoked=self._source(events,source_id)
        if revoked or not _token(evidence_id) or not _token(artifact_kind) or artifact_kind not in ARTIFACTS or not _digest(digest):
            raise ValueError("invalid evidence submission")
        if any(e["event"]=="evidence_submitted" and e["evidence_id"]==evidence_id for e in events):
            raise ValueError("evidence already registered")
        return self._append(events,actor,now,"evidence_submitted",source_id=source_id,evidence_id=evidence_id,
                            artifact_kind=artifact_kind,digest=digest)

    def review(self,evidence_id,digest,outcome,review_ref,*,rights_ref=None,tenant,roles,actor,now,checkpoint):
        self._auth(tenant,roles,actor,"evidence_reviewer")
        events=self._events(checkpoint)
        evidence,reviewed,withdrawn=self._evidence(events,evidence_id)
        source,origin,revoked=self._source(events,evidence["source_id"])
        if not origin or revoked or reviewed or withdrawn:
            raise ValueError("attested active source and unreviewed evidence required")
        if actor in (source["actor"],origin["actor"],evidence["actor"]):
            raise PermissionError("separate evidence reviewer required")
        if digest!=evidence["digest"] or not _token(outcome) or outcome not in OUTCOMES or not _token(review_ref):
            raise ValueError("review must bind exact evidence digest and decision")
        if rights_ref is not None and (evidence["artifact_kind"]!="learning_label" or not _token(rights_ref)):
            raise ValueError("invalid rights review reference")
        return self._append(events,actor,now,"evidence_reviewed",evidence_id=evidence_id,
                            digest=digest,outcome=outcome,review_ref=review_ref,rights_ref=rights_ref)

    def withdraw(self,evidence_id,reason_ref,*,tenant,roles,actor,now,checkpoint):
        self._auth(tenant,roles,actor,"evidence_reviewer")
        events=self._events(checkpoint)
        evidence,_,withdrawn=self._evidence(events,evidence_id)
        source,origin,_=self._source(events,evidence["source_id"])
        if withdrawn or not _token(reason_ref):
            raise ValueError("invalid evidence withdrawal")
        if actor in (source["actor"],evidence["actor"]) or (origin and actor==origin["actor"]):
            raise PermissionError("separate withdrawal reviewer required")
        return self._append(events,actor,now,"evidence_withdrawn",evidence_id=evidence_id,reason_ref=reason_ref)

    def receipt(self,evidence_id,*,tenant,roles,actor,checkpoint):
        self._auth(tenant,roles,actor,"analyst")
        events=self._events(checkpoint)
        evidence,reviewed,withdrawn=self._evidence(events,evidence_id)
        source,origin,revoked=self._source(events,evidence["source_id"])
        state=("revoked_source" if revoked else "withdrawn_evidence" if withdrawn else
               "unattested_origin" if not origin else "origin_attested_only" if not reviewed else reviewed["outcome"])
        return dict(synthetic=True,source_kind=source["kind"],artifact_kind=evidence["artifact_kind"],
                    digest=evidence["digest"],state=state,
                    origin_attested=bool(origin),source_active=not revoked,
                    review_attested=bool(reviewed),external_truth_established=False,
                    eligible_for_label_review=(state=="corroborated" and evidence["artifact_kind"]=="learning_label"
                                               and bool(reviewed["rights_ref"])),auto_alert=False,auto_train=False)


def review_with_provenance(ledger,rows,scope,end,as_of,registry,evidence_id,checkpoint,*,tenant,roles,actor,categories):
    """Additional opt-in lab gate; no change to existing screening/safety routing."""
    if registry.scope!=scope:
        raise PermissionError("review/registry scope mismatch")
    receipt=registry.receipt(evidence_id,tenant=tenant,roles=roles,actor=actor,checkpoint=checkpoint)
    result=review_escalation(ledger,rows,scope,end,as_of,tenant=tenant,roles=roles,categories=categories)
    base=dict(synthetic=True,source_state=receipt["state"],review_candidates=[],auto_alert=False,
              external_truth_established=False)
    if result["status"]!="review_only":
        return dict(base,status="blocked_measurement")
    if receipt["artifact_kind"]!="weekly_manifest" or receipt["digest"]!=result["evidence_digest"]:
        return dict(base,status="blocked_evidence_mismatch")
    if receipt["state"]!="corroborated":
        return dict(base,status="blocked_source_review")
    return dict(base,status="review_only",review_candidates=result["review_candidates"],
                evidence_digest=result["evidence_digest"])


def learning_review_gate(registry,evidence_id,content,checkpoint,*,tenant,roles,actor):
    """Only admits exact synthetic artifact for further independent label review."""
    receipt=registry.receipt(evidence_id,tenant=tenant,roles=roles,actor=actor,checkpoint=checkpoint)
    eligible=receipt["eligible_for_label_review"] and receipt["digest"]==artifact_digest(content)
    return dict(status="eligible_for_label_review" if eligible else "blocked",synthetic=True,
                training_approved=False,independent_holdout=False,auto_train=False)
