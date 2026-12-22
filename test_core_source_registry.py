import unittest
from datetime import date,datetime,timezone,timedelta
from dataclasses import replace
from secrets import token_bytes
from quality_lab.core_alert_demo import example
from quality_lab.core_alert_review import review_escalation
from quality_lab.core_source_registry import SourceRegistry,artifact_digest,review_with_provenance,learning_review_gate
from quality_lab.core_source_demo import run_source_demo

D=date(2026,12,12)
NOW=datetime(2026,12,12,12,tzinfo=timezone.utc)
REG=dict(tenant="demo",roles={"source_registrar"},actor="registrar",now=NOW)
ORI=dict(tenant="demo",roles={"source_verifier"},actor="origin",now=NOW)
SUB=dict(tenant="demo",roles={"evidence_submitter"},actor="submitter",now=NOW)
REV=dict(tenant="demo",roles={"evidence_reviewer"},actor="reviewer",now=NOW)
AN=dict(tenant="demo",roles={"analyst"},actor="analyst")


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.l,self.r,self.scope=example(D)
        self.registry=SourceRegistry(self.scope,"registry-1",token_bytes(32))
        self.cp=self.registry.register("source","public_social","identity",checkpoint=self.registry.checkpoint(),**REG)
        self.digest=artifact_digest(b"claim")

    def attest(self):
        self.cp=self.registry.attest("source","origin-ref",checkpoint=self.cp,**ORI)

    def submit(self,kind="claim",digest=None):
        self.cp=self.registry.submit("source","evidence",kind,digest or self.digest,checkpoint=self.cp,**SUB)

    def review(self,outcome="corroborated",digest=None,auth=REV,rights=None):
        self.cp=self.registry.review("evidence",digest or self.digest,outcome,"review-ref",rights_ref=rights,checkpoint=self.cp,**auth)

    def receipt(self):
        return self.registry.receipt("evidence",checkpoint=self.cp,**AN)

    def manifest(self):
        self.digest=review_escalation(self.l,self.r,self.scope,D,D,tenant="demo",roles={"analyst"},categories={"delivery_delay"})["evidence_digest"]
        self.submit("weekly_manifest")

    def gate(self,l=None,r=None):
        return review_with_provenance(self.l if l is None else l,self.r if r is None else r,self.scope,D,D,
                                      self.registry,"evidence",self.cp,categories={"delivery_delay"},**AN)

    def test_demo(self):
        d=run_source_demo(D)
        self.assertEqual((d["claim"],d["identity_only"],d["pending"],d["approved"],d["candidates"],d["revoked"],d["learning"]),
                         ("unattested_origin","origin_attested_only","blocked_source_review","review_only",1,"blocked_source_review","eligible_for_label_review"))
        self.assertFalse(d["training_approved"])

    def test_origin_is_not_truth(self):
        self.submit()
        self.assertEqual(self.receipt()["state"],"unattested_origin")
        self.attest()
        s=self.receipt()
        self.assertEqual(s["state"],"origin_attested_only")
        self.assertFalse(s["external_truth_established"])

    def test_review_requires_origin(self):
        self.submit()
        with self.assertRaisesRegex(ValueError,"attested"):
            self.review()

    def test_no_self_attestation(self):
        with self.assertRaises(PermissionError):
            self.registry.attest("source","ref",checkpoint=self.cp,**dict(ORI,actor="registrar"))

    def test_no_self_review(self):
        self.attest(); self.submit()
        for actor in ("registrar","origin","submitter"):
            with self.assertRaises(PermissionError):
                self.review(auth=dict(REV,actor=actor))

    def test_digest_mismatch_review(self):
        self.attest(); self.submit()
        with self.assertRaisesRegex(ValueError,"digest"):
            self.review(digest=artifact_digest(b"changed"))

    def test_claim_corroboration_does_not_approve_learning(self):
        self.attest(); self.submit(); self.review()
        s=self.receipt()
        self.assertEqual(s["state"],"corroborated")
        self.assertFalse(s["eligible_for_label_review"])
        self.assertFalse(s["external_truth_established"])

    def test_contradiction_blocks_manifest(self):
        self.attest(); self.manifest(); self.review("contradicted")
        self.assertEqual(self.gate()["status"],"blocked_source_review")

    def test_insufficient_blocks_manifest(self):
        self.attest(); self.manifest(); self.review("insufficient")
        self.assertEqual(self.gate()["status"],"blocked_source_review")

    def test_attested_only_blocks_manifest(self):
        self.attest(); self.manifest()
        self.assertEqual(self.gate()["status"],"blocked_source_review")

    def test_corroborated_manifest_review_only(self):
        self.attest(); self.manifest(); self.review()
        r=self.gate()
        self.assertEqual(r["review_candidates"],["delivery_delay"])
        self.assertFalse(r["auto_alert"])

    def test_same_counts_changed_reference_blocks(self):
        self.attest(); self.manifest(); self.review()
        l=list(self.l); l[-1]=replace(l[-1],coverage_ref="changed")
        self.assertEqual(self.gate(l=l)["status"],"blocked_evidence_mismatch")

    def test_claim_digest_not_manifest(self):
        self.attest()
        self.digest=review_escalation(self.l,self.r,self.scope,D,D,tenant="demo",roles={"analyst"},categories={"delivery_delay"})["evidence_digest"]
        self.submit("claim"); self.review()
        self.assertEqual(self.gate()["status"],"blocked_evidence_mismatch")

    def test_incomplete_measurement_blocked(self):
        self.attest(); self.manifest(); self.review()
        self.assertEqual(self.gate(l=self.l[:-1])["status"],"blocked_measurement")

    def test_revocation_retroactively_blocks_receipt(self):
        self.attest(); self.manifest(); self.review()
        self.cp=self.registry.revoke("source","revocation",checkpoint=self.cp,**ORI)
        self.assertEqual(self.receipt()["state"],"revoked_source")
        self.assertEqual(self.gate()["status"],"blocked_source_review")

    def test_withdrawn_evidence_blocks(self):
        self.attest(); self.manifest(); self.review()
        self.cp=self.registry.withdraw("evidence","withdrawal",checkpoint=self.cp,**REV)
        self.assertEqual(self.receipt()["state"],"withdrawn_evidence")
        self.assertEqual(self.gate()["status"],"blocked_source_review")

    def test_learning_without_rights(self):
        self.attest(); self.submit("learning_label"); self.review()
        self.assertEqual(learning_review_gate(self.registry,"evidence",b"claim",self.cp,**AN)["status"],"blocked")

    def test_learning_with_rights_is_not_training(self):
        self.attest(); self.submit("learning_label"); self.review(rights="rights-ref")
        r=learning_review_gate(self.registry,"evidence",b"claim",self.cp,**AN)
        self.assertEqual(r["status"],"eligible_for_label_review")
        self.assertFalse(r["training_approved"])
        self.assertFalse(r["independent_holdout"])
        self.assertFalse(r["auto_train"])

    def test_changed_learning_content(self):
        self.attest(); self.submit("learning_label"); self.review(rights="rights-ref")
        self.assertEqual(learning_review_gate(self.registry,"evidence",b"changed",self.cp,**AN)["status"],"blocked")

    def test_foreign_tenant_and_role(self):
        self.submit()
        for auth in (dict(AN,tenant="other"),dict(AN,roles={"viewer"})):
            with self.assertRaises(PermissionError):
                self.registry.receipt("evidence",checkpoint=self.cp,**auth)

    def test_foreign_scope_gate(self):
        self.submit()
        with self.assertRaises(PermissionError):
            review_with_provenance(self.l,self.r,replace(self.scope,service="other"),D,D,self.registry,"evidence",self.cp,
                                   categories={"delivery_delay"},**AN)

    def test_checkpoint_and_tampering(self):
        old=self.cp; self.submit()
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.registry.receipt("evidence",checkpoint=old,**AN)
        self.registry._chain.entries[-1]["event"]["digest"]="0"*64
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.receipt()

    def test_truncation(self):
        self.submit()
        self.registry._chain.entries.pop()
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.receipt()

    def test_duplicate_submission_and_review(self):
        self.attest(); self.submit()
        with self.assertRaisesRegex(ValueError,"already"):
            self.submit()
        self.review()
        with self.assertRaisesRegex(ValueError,"unreviewed"):
            self.review()

    def test_timestamp_order(self):
        with self.assertRaisesRegex(ValueError,"non-monotonic"):
            self.registry.attest("source","ref",checkpoint=self.cp,**dict(ORI,now=NOW-timedelta(seconds=1)))

    def test_revoked_source_cannot_submit(self):
        self.cp=self.registry.revoke("source","reason",checkpoint=self.cp,**ORI)
        with self.assertRaisesRegex(ValueError,"invalid evidence"):
            self.submit()

    def test_public_receipt_omits_sensitive_tokens(self):
        self.attest(); self.submit(); self.review()
        s=str(self.receipt())
        for token in ("registrar","submitter","reviewer","identity","origin-ref","review-ref"):
            self.assertNotIn(token,s)
