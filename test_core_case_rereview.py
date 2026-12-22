import json
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date,timedelta
from pathlib import Path
from secrets import token_bytes
from tempfile import TemporaryDirectory
from quality_lab.core_alert_demo import example
from quality_lab.core_alert_review import review_escalation
from quality_lab.core_case_demo import _time,followup_fixture
from quality_lab.core_case_store import empty_checkpoint
from quality_lab.core_linked_case_store import LinkedCaseStore
from quality_lab.core_case_rereview_demo import run_rereview_demo

D=date(2026,12,2)
REG=dict(tenant="demo",roles={"source_registrar"},actor="registrar")
ORI=dict(tenant="demo",roles={"source_verifier"},actor="origin")
SUB=dict(tenant="demo",roles={"evidence_submitter"},actor="submitter")
REV=dict(tenant="demo",roles={"evidence_reviewer"},actor="reviewer")
AN=dict(tenant="demo",roles={"analyst"},actor="analyst")
OWN=dict(tenant="demo",roles={"case_owner"},actor="owner")
VER=dict(tenant="demo",roles={"analyst","case_verifier"},actor="verifier")
CLOSE=dict(tenant="demo",roles={"analyst","case_reviewer"},actor="closer")
RR=dict(tenant="demo",roles={"analyst","case_evidence_reviewer"},actor="rereviewer")


class ReReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"rereview.sqlite"
        self.keys=(token_bytes(32),token_bytes(32))
        self.store=LinkedCaseStore(self.path,*self.keys)
        self.l,self.r,self.scope=example(D)
        self.regid="registry"
        self.h=empty_checkpoint()
        self.cp=empty_checkpoint()
        self.ident=(self.scope,"case-1","delivery_delay")
        self.digest=self.review_digest(self.l,self.r,D)
        self.attest("source-1","evidence-1",self.digest,_time(D,8))
        self.attest("source-2","evidence-2",self.digest,_time(D,8))
        self.cp=self.store.apply_linked(*self.ident,self.cp,self.regid,self.h,"open",
            self.l,self.r,D,evidence_id="evidence-1",now=_time(D,9),**AN)

    def raw(self,sql,args=()):
        with closing(sqlite3.connect(self.path)) as db,db:
            return db.execute(sql,args).fetchall()

    def review_digest(self,l,r,end):
        return review_escalation(l,r,self.scope,end,end,tenant="demo",roles={"analyst"},categories={"delivery_delay"})["evidence_digest"]

    def source(self,operation,*args,now,auth):
        self.h=self.store.sources.apply(self.scope,self.regid,self.h,operation,*args,now=now,**auth)

    def attest(self,source,evidence,digest,now,kind="weekly_manifest"):
        self.source("register",source,"internal_record","identity-"+source,now=now,auth=REG)
        self.source("attest",source,"origin-"+source,now=now,auth=ORI)
        self.source("submit",source,evidence,kind,digest,now=now,auth=SUB)
        self.source("review",evidence,digest,"corroborated","review-"+evidence,now=now,auth=REV)

    def revoke(self,source="source-1",now=None):
        self.source("revoke",source,"reason",now=now or _time(D,10),auth=ORI)

    def replace(self,receipt="evidence-2",seq=1,l=None,r=None,now=None,auth=RR,head=None):
        out=self.store.re_review(*self.ident,self.cp,self.regid,head or self.h,seq,receipt,
            self.l if l is None else l,self.r if r is None else r,"decision",
            now=now or _time(D,11),**auth)
        self.cp=out["checkpoint"]
        return out

    def impact(self):
        return self.store.impact(self.scope,self.regid,self.h,{"case-1":("delivery_delay",self.cp,None)},**AN)["cases"][0]

    def summary(self):
        return self.store.cases.summary(*self.ident,self.cp,**AN)

    def implement(self):
        self.cp=self.store.cases.apply(*self.ident,self.cp,"acknowledge",now=_time(D,11),**AN)
        self.cp=self.store.cases.apply(*self.ident,self.cp,"assign","owner","action",now=_time(D,13),**AN)
        self.cp=self.store.cases.apply(*self.ident,self.cp,"implement","implementation",now=_time(D+timedelta(days=1),13),**OWN)

    def measure(self,kind="decrease"):
        self.implement()
        self.ml,self.mr,self.end=followup_fixture(D,kind=kind)
        digest=self.review_digest(self.ml,self.mr,self.end)
        self.attest("followup-1","measurement-1",digest,_time(self.end,8))
        self.attest("followup-2","measurement-2",digest,_time(self.end,8))
        self.cp=self.store.apply_linked(*self.ident,self.cp,self.regid,self.h,"measure",self.ml,self.mr,
            evidence_id="measurement-1",now=_time(self.end,9),**VER)

    def test_demo_roundtrip(self):
        x=run_rereview_demo(D+timedelta(days=1))
        self.assertEqual((x["before"],x["after"],x["status"],x["state"],x["rate"],x["events"]),
                         (1,0,"revalidated","detected",11.43,2))

    def test_preserves_original_signed_entry(self):
        raw=self.raw("SELECT entry FROM case_events_v1 WHERE seq=1")
        self.revoke()
        self.assertEqual(self.impact()["status"],"requires_re_review")
        out=self.replace()
        self.assertEqual(out["status"],"revalidated")
        self.assertEqual(self.raw("SELECT entry FROM case_events_v1 WHERE seq=1"),raw)
        self.assertEqual(self.impact()["status"],"current")
        self.assertEqual(self.summary()["baseline_rate"],11.43)
        self.assertEqual(self.summary()["state"],"detected")

    def test_no_replacement_if_current(self):
        with self.assertRaisesRegex(ValueError,"only revoked"):
            self.replace()

    def test_changed_projection_records_new_assessment(self):
        self.revoke()
        l=list(self.l); l[-1]=replace(l[-1],coverage_ref="different")
        self.attest("source-3","evidence-3",self.review_digest(l,self.r,D),_time(D,10))
        out=self.replace(receipt="evidence-3",l=l)
        self.assertEqual(out["status"],"new_assessment_required")
        self.assertEqual(self.impact()["status"],"requires_re_review")
        self.assertEqual(self.impact()["re_review_decisions"][0]["decision"],"evidence_revision_required")
        self.assertEqual(self.summary()["baseline_rate"],11.43)

    def test_changed_counts_recompute_candidate_without_rewriting(self):
        self.revoke()
        # Increase exposure with unchanged complaint counts; new rate will not trigger.
        l=[replace(x,transactions=x.transactions*6) if x.day>=D-timedelta(days=7) else x for x in self.l]
        self.attest("source-3","evidence-3",self.review_digest(l,self.r,D),_time(D,10))
        out=self.replace(receipt="evidence-3",l=l)
        self.assertEqual((out["status"],out["recalculated_qualifies"],out["recalculated_rate"]),
                         ("new_assessment_required",False,1.90))
        self.assertEqual(self.summary()["baseline_rate"],11.43)

    def test_receipt_digest_mismatch(self):
        self.revoke()
        l=list(self.l); l[-1]=replace(l[-1],coverage_ref="different")
        with self.assertRaisesRegex(ValueError,"digest mismatch"):
            self.replace(l=l)
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1"),[(1,)])

    def test_incomplete_manifest_rejected(self):
        self.revoke()
        with self.assertRaisesRegex(ValueError,"unavailable"):
            self.replace(l=self.l[:-1])

    def test_revoked_replacement_rejected(self):
        self.revoke(); self.revoke("source-2")
        with self.assertRaisesRegex(ValueError,"active corroborated"):
            self.replace()

    def test_unreviewed_replacement_rejected(self):
        self.revoke()
        self.source("submit","source-2","pending","weekly_manifest",self.digest,now=_time(D,10),auth=SUB)
        with self.assertRaisesRegex(ValueError,"active corroborated"):
            self.replace(receipt="pending")

    def test_same_source_replacement_rejected(self):
        self.source("submit","source-1","same-source","weekly_manifest",self.digest,now=_time(D,10),auth=SUB)
        self.source("review","same-source",self.digest,"corroborated","review-same",now=_time(D,10),auth=REV)
        self.source("withdraw","evidence-1","reason",now=_time(D,10),auth=REV)
        with self.assertRaisesRegex(ValueError,"different source"):
            self.replace(receipt="same-source")

    def test_wrong_role_and_tenant(self):
        self.revoke()
        for auth in (AN,dict(RR,tenant="other"),dict(RR,roles={"case_evidence_reviewer"})):
            with self.assertRaises(PermissionError):
                self.replace(auth=auth)

    def test_no_conflicted_reviewer(self):
        self.revoke()
        for actor in ("analyst","registrar","origin","submitter","reviewer"):
            with self.assertRaises(PermissionError):
                self.replace(auth=dict(RR,actor=actor))

    def test_stale_registry(self):
        old=self.h
        self.revoke()
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.replace(head=old)

    def test_unknown_target(self):
        self.revoke()
        with self.assertRaisesRegex(ValueError,"unknown linked"):
            self.replace(seq=9)

    def test_backdated_rereview(self):
        self.revoke()
        with self.assertRaisesRegex(ValueError,"predates"):
            self.replace(now=_time(D,9))

    def test_replacement_revocation_requeues_and_second_revalidation(self):
        self.revoke(); self.replace()
        self.attest("source-3","evidence-3",self.digest,_time(D,12))
        self.revoke("source-2",_time(D,12))
        self.assertEqual(self.impact()["status"],"requires_re_review")
        self.replace(receipt="evidence-3",now=_time(D,13))
        self.assertEqual(self.impact()["status"],"current")
        self.assertEqual(len(self.impact()["re_review_decisions"]),2)

    def test_measurement_revalidation_allows_closure(self):
        self.measure()
        self.revoke("followup-1",_time(self.end,10))
        self.replace(receipt="measurement-2",seq=5,l=self.ml,r=self.mr,now=_time(self.end,11))
        self.cp=self.store.apply_linked(*self.ident,self.cp,self.regid,self.h,"close","decision",now=_time(self.end,12),**CLOSE)
        self.assertEqual(self.summary()["state"],"reviewed_closed")
        self.assertEqual(self.summary()["followup_rate"],2.86)

    def test_historically_closed_state_preserved(self):
        self.measure()
        self.cp=self.store.apply_linked(*self.ident,self.cp,self.regid,self.h,"close","decision",now=_time(self.end,11),**CLOSE)
        self.revoke("source-1",_time(self.end,12))
        self.replace(now=_time(self.end,13))
        self.assertEqual(self.summary()["state"],"reviewed_closed")
        self.assertEqual(self.impact()["status"],"current")

    def test_multiple_issues_only_target_resolved(self):
        self.measure()
        self.revoke("source-1",_time(self.end,10))
        self.revoke("followup-1",_time(self.end,10))
        self.replace(now=_time(self.end,11))
        self.assertEqual(self.impact()["issues"],[dict(seq=5,cycle=1,reason="revoked_source")])
        self.assertEqual(self.impact()["status"],"requires_re_review")

    def test_needs_followup_state_can_reassign_after_revalidation(self):
        self.measure("increase")
        self.revoke("followup-1",_time(self.end,10))
        self.replace(receipt="measurement-2",seq=5,l=self.ml,r=self.mr,now=_time(self.end,11))
        self.assertEqual(self.summary()["state"],"needs_followup")
        self.cp=self.store.cases.apply(*self.ident,self.cp,"reassign","owner","action2","revision",
                                       now=_time(self.end,12),**AN)
        self.assertEqual(self.summary()["state"],"assigned")

    def test_tamper_revalidation(self):
        self.revoke(); self.replace()
        e=json.loads(self.raw("SELECT entry FROM case_events_v1 WHERE seq=2")[0][0])
        e["event"]["replacement"]["evidence_id"]="forged"
        self.raw("UPDATE case_events_v1 SET entry=? WHERE seq=2",(json.dumps(e),))
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.impact()


    def changed_revision(self):
        self.revoke()
        l=[replace(x,transactions=x.transactions*6) if x.day>=D-timedelta(days=7) else x for x in self.l]
        self.attest("source-3","evidence-3",self.review_digest(l,self.r,D),_time(D,10))
        self.replace(receipt="evidence-3",l=l)
        return l

    def approve(self,l,seq=2,now=None,auth=None,head=None,case_head=None,r=None):
        if auth is None:
            auth=dict(tenant="demo",roles={"analyst","case_correction_reviewer"},actor="corrector")
        out=self.store.approve_correction(*self.ident,case_head or self.cp,self.regid,head or self.h,
            seq,l,self.r if r is None else r,"approval",now=now or _time(D,12),**auth)
        self.cp=out["checkpoint"]
        return out

    def test_correction_approved_preserves_history(self):
        l=self.changed_revision()
        before=self.raw("SELECT entry FROM case_events_v1 ORDER BY seq")
        self.assertEqual(self.impact()["corrected_assessments"][0]["status"],"awaiting_correction_approval")
        out=self.approve(l)
        self.assertEqual((out["status"],out["corrected_rate"],out["corrected_qualifies"]),("correction_approved",1.90,False))
        self.assertEqual(self.raw("SELECT entry FROM case_events_v1 WHERE seq<=2 ORDER BY seq"),before)
        self.store=LinkedCaseStore(self.path,*self.keys)
        self.assertEqual(self.summary()["baseline_rate"],11.43)
        self.assertEqual(self.summary()["state"],"detected")
        imp=self.impact()
        self.assertEqual(imp["status"],"requires_re_review")
        self.assertEqual(imp["corrected_assessments"][0]["status"],"correction_approved")
        self.assertTrue(out["historical_case_blocked"])
        self.assertFalse(out["auto_action"])

    def test_correction_not_auto_closure(self):
        l=self.changed_revision(); self.approve(l)
        with self.assertRaisesRegex(ValueError,"prior evidence"):
            self.store.apply_linked(*self.ident,self.cp,self.regid,self.h,"close","closure",now=_time(D,13),**CLOSE)
        self.assertEqual(self.cp[0],3)

    def test_correction_rejects_recomputed_mismatch(self):
        self.changed_revision()
        with self.assertRaisesRegex(ValueError,"recomputation mismatch"):
            self.approve(self.l)
        self.assertEqual(self.cp[0],2)

    def test_correction_roles_and_tenant(self):
        l=self.changed_revision()
        for auth in (RR,dict(AN,roles={"case_correction_reviewer"}),dict(AN,tenant="other",roles={"analyst","case_correction_reviewer"})):
            with self.assertRaises(PermissionError):
                self.approve(l,auth=auth)

    def test_correction_reviewer_must_be_independent(self):
        l=self.changed_revision()
        for actor in ("rereviewer","analyst","registrar","origin","submitter","reviewer"):
            with self.assertRaises(PermissionError):
                self.approve(l,auth=dict(tenant="demo",roles={"analyst","case_correction_reviewer"},actor=actor))

    def test_correction_no_duplicate_approval(self):
        l=self.changed_revision(); self.approve(l)
        with self.assertRaisesRegex(ValueError,"already approved or superseded"):
            self.approve(l)
        self.assertEqual(self.cp[0],3)

    def test_correction_rejects_non_revision(self):
        self.revoke(); self.replace()
        with self.assertRaisesRegex(ValueError,"changed evidence revision"):
            self.approve(self.l)

    def test_correction_superseded_revision_rejected(self):
        l=self.changed_revision()
        self.replace(receipt="evidence-2",now=_time(D,12))
        with self.assertRaisesRegex(ValueError,"superseded"):
            self.approve(l,now=_time(D,13))
        self.assertEqual(self.impact()["corrected_assessments"],[])

    def test_correction_revoked_before_approval(self):
        l=self.changed_revision(); self.revoke("source-3",_time(D,12))
        with self.assertRaisesRegex(ValueError,"no longer valid"):
            self.approve(l,now=_time(D,13))
        self.assertEqual(self.impact()["corrected_assessments"][0]["status"],"correction_evidence_invalid")

    def test_correction_revoked_after_approval(self):
        l=self.changed_revision(); self.approve(l)
        self.revoke("source-3",_time(D,13))
        self.assertEqual(self.impact()["corrected_assessments"][0]["status"],"correction_evidence_invalid")
        self.assertEqual(self.impact()["status"],"requires_re_review")

    def test_correction_stale_registry(self):
        l=self.changed_revision(); old=self.h
        self.attest("source-4","evidence-4",self.digest,_time(D,12))
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.approve(l,head=old)

    def test_correction_stale_case(self):
        l=self.changed_revision(); old=self.cp
        self.approve(l)
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.approve(l,case_head=old)

    def test_correction_backdated(self):
        l=self.changed_revision()
        with self.assertRaisesRegex(ValueError,"non-monotonic"):
            self.approve(l,now=_time(D,10))

    def test_correction_tampered_approval(self):
        l=self.changed_revision(); self.approve(l)
        e=json.loads(self.raw("SELECT entry FROM case_events_v1 WHERE seq=3")[0][0])
        e["event"]["corrected_rate"]=99
        self.raw("UPDATE case_events_v1 SET entry=? WHERE seq=3",(json.dumps(e),))
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.impact()

    def test_correction_after_historical_closure(self):
        self.measure()
        self.cp=self.store.apply_linked(*self.ident,self.cp,self.regid,self.h,"close","decision",now=_time(self.end,11),**CLOSE)
        self.revoke("followup-1",_time(self.end,12))
        l=list(self.ml); l[-1]=replace(l[-1],coverage_ref="corrected")
        self.attest("followup-3","measurement-3",self.review_digest(l,self.mr,self.end),_time(self.end,12))
        self.replace(receipt="measurement-3",seq=5,l=l,r=self.mr,now=_time(self.end,13))
        out=self.approve(l,seq=7,r=self.mr,now=_time(self.end,14))
        self.assertEqual(out["historical_state"],"reviewed_closed")
        self.assertEqual(out["corrected_rate"],2.86)
        self.assertTrue(out["historical_case_blocked"])
        self.assertEqual(self.impact()["status"],"requires_re_review")

    def test_correction_reapproval_after_new_rereview(self):
        l=self.changed_revision(); self.approve(l)
        self.revoke("source-3",_time(D,13))
        self.attest("source-4","evidence-4",self.review_digest(l,self.r,D),_time(D,13))
        self.replace(receipt="evidence-4",l=l,now=_time(D,14))
        self.assertEqual(self.impact()["corrected_assessments"][0]["status"],"awaiting_correction_approval")
        self.approve(l,seq=4,now=_time(D,15))
        self.assertEqual(self.impact()["corrected_assessments"][0]["status"],"correction_approved")

    def test_correction_demo(self):
        x=run_rereview_demo(D+timedelta(days=1),changed=True)
        self.assertEqual((x["historical_rate"],x["corrected_rate"],x["qualifies"],x["pending"],x["approved"],x["blocked"],x["events"]),
                         (11.43,1.90,False,1,1,1,3))


    def qualifying_correction(self):
        self.revoke()
        l=list(self.l); l[-1]=replace(l[-1],coverage_ref="new-evidence")
        self.attest("source-3","evidence-3",self.review_digest(l,self.r,D),_time(D,10))
        self.replace(receipt="evidence-3",l=l)
        self.approve(l)
        return l

    def dispose(self,l,successor_id=None,seq=3,now=None,auth=None,head=None,case_head=None):
        if auth is None:
            auth=dict(tenant="demo",roles={"analyst","case_disposition_reviewer"},actor="disposer")
        out=self.store.dispose_corrected_detection(*self.ident,case_head or self.cp,self.regid,head or self.h,
            seq,l,self.r,"disposition",successor_id=successor_id,now=now or _time(D,13),**auth)
        self.cp=out["checkpoint"]
        return out

    def test_disposition_nonqualifying_no_successor(self):
        l=self.changed_revision(); self.approve(l)
        before=self.raw("SELECT entry FROM case_events_v1 ORDER BY seq")
        out=self.dispose(l)
        self.assertEqual(out["status"],"corrected_screen_not_qualifying")
        self.assertIsNone(out["successor_checkpoint"])
        self.assertEqual(self.raw("SELECT entry FROM case_events_v1 WHERE seq<=3 ORDER BY seq"),before)
        self.assertEqual(self.summary()["baseline_rate"],11.43)
        self.assertEqual(self.summary()["state"],"detected")
        self.assertEqual(self.impact()["dispositions"][0]["status"],"recorded")
        self.assertTrue(out["historical_case_frozen"])

    def test_disposition_qualifying_successor_atomic_lineage(self):
        l=self.qualifying_correction()
        out=self.dispose(l,"case-2")
        self.assertEqual(out["status"],"successor_opened")
        self.store=LinkedCaseStore(self.path,*self.keys)
        child=out["successor_checkpoint"]
        inventory={"case-1":("delivery_delay",self.cp,None),"case-2":("delivery_delay",child,None)}
        impact=self.store.impact(self.scope,self.regid,self.h,inventory,**AN)
        self.assertEqual(impact["cases"][0]["dispositions"][0]["link_status"],"verified_opening_link")
        self.assertEqual(impact["cases"][1]["supersedes"]["case_id"],"case-1")
        self.assertEqual(impact["cases"][1]["status"],"current")
        self.assertEqual(self.store.cases.summary(self.scope,"case-2","delivery_delay",child,**AN)["state"],"detected")
        cp=self.store.cases.apply(self.scope,"case-2","delivery_delay",child,"acknowledge",now=_time(D,14),**AN)
        self.assertEqual(cp[0],2)

    def test_disposition_qualifying_requires_successor(self):
        l=self.qualifying_correction()
        with self.assertRaisesRegex(ValueError,"successor required"):
            self.dispose(l)

    def test_disposition_nonqualifying_rejects_successor(self):
        l=self.changed_revision(); self.approve(l)
        with self.assertRaisesRegex(ValueError,"successor required"):
            self.dispose(l,"case-2")

    def test_disposition_no_same_id_or_duplicate(self):
        l=self.qualifying_correction()
        with self.assertRaisesRegex(ValueError,"distinct successor"):
            self.dispose(l,"case-1")
        self.dispose(l,"case-2")
        with self.assertRaisesRegex(ValueError,"frozen"):
            self.dispose(l,"case-3")

    def test_disposition_successor_collision_rolls_back(self):
        l=self.qualifying_correction()
        self.store.apply_linked(self.scope,"case-2","delivery_delay",empty_checkpoint(),self.regid,self.h,
            "open",l,self.r,D,evidence_id="evidence-3",now=_time(D,12),**AN)
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.dispose(l,"case-2")
        self.assertEqual(self.cp[0],3)
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1 WHERE case_id='case-1'"),[(3,)])

    def test_disposition_parent_write_failure_rolls_back_child(self):
        from unittest.mock import patch
        l=self.qualifying_correction()
        original=self.store.cases._insert
        def fail_parent(db,case,entry):
            if case.case_id=="case-1":
                raise sqlite3.OperationalError("fixture parent failure")
            return original(db,case,entry)
        with patch.object(self.store.cases,"_insert",side_effect=fail_parent):
            with self.assertRaises(sqlite3.OperationalError):
                self.dispose(l,"case-2")
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1 WHERE case_id='case-2'"),[(0,)])
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1 WHERE case_id='case-1'"),[(3,)])

    def test_disposition_frozen_case_direct_and_linked_transitions(self):
        l=self.changed_revision(); self.approve(l); self.dispose(l)
        with self.assertRaisesRegex(ValueError,"frozen"):
            self.store.cases.apply(*self.ident,self.cp,"acknowledge",now=_time(D,14),**AN)
        with self.assertRaisesRegex(ValueError,"frozen"):
            self.store.cases.prepare(*self.ident,self.cp,"acknowledge",now=_time(D,14),**AN)
        with self.assertRaisesRegex(ValueError,"frozen"):
            self.store.apply_linked(*self.ident,self.cp,self.regid,self.h,"close","decision",now=_time(D,14),**CLOSE)
        with self.assertRaisesRegex(ValueError,"frozen"):
            self.replace(receipt="evidence-2",now=_time(D,14))

    def test_disposition_stale_case_and_registry(self):
        l=self.qualifying_correction(); old_h=self.h; old_cp=self.cp
        self.attest("source-4","evidence-4",self.digest,_time(D,12))
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.dispose(l,"case-2",head=old_h)
        self.dispose(l,"case-2")
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.dispose(l,"case-3",case_head=old_cp)

    def test_disposition_scope_and_role(self):
        l=self.qualifying_correction()
        for auth in (AN,RR,dict(AN,roles={"case_disposition_reviewer"}),dict(AN,tenant="other",roles={"analyst","case_disposition_reviewer"})):
            with self.assertRaises(PermissionError):
                self.dispose(l,"case-2",auth=auth)

    def test_disposition_distinct_reviewer(self):
        l=self.qualifying_correction()
        for actor in ("analyst","rereviewer","corrector","registrar","origin","submitter","reviewer"):
            auth=dict(tenant="demo",roles={"analyst","case_disposition_reviewer"},actor=actor)
            with self.assertRaises(PermissionError):
                self.dispose(l,"case-2",auth=auth)

    def test_disposition_rejects_unapproved(self):
        l=self.changed_revision()
        with self.assertRaisesRegex(ValueError,"approved corrected detection"):
            self.dispose(l,seq=2)

    def test_disposition_rejects_mismatch(self):
        l=self.qualifying_correction()
        with self.assertRaisesRegex(ValueError,"recomputation mismatch"):
            self.dispose(self.l,"case-2")

    def test_disposition_rejects_revoked_correction(self):
        l=self.qualifying_correction()
        self.revoke("source-3",_time(D,13))
        with self.assertRaisesRegex(ValueError,"no longer valid"):
            self.dispose(l,"case-2",now=_time(D,14))

    def test_disposition_revocation_flags_parent_and_child(self):
        l=self.qualifying_correction(); out=self.dispose(l,"case-2")
        self.revoke("source-3",_time(D,14))
        impact=self.store.impact(self.scope,self.regid,self.h,
            {"case-1":("delivery_delay",self.cp,None),"case-2":("delivery_delay",out["successor_checkpoint"],None)},**AN)
        self.assertEqual(impact["cases"][0]["dispositions"][0]["status"],"disposition_evidence_invalid")
        self.assertEqual(impact["cases"][1]["status"],"requires_re_review")
        self.assertEqual(impact["requires_re_review"],2)
        self.assertFalse(impact["auto_action"])

    def test_disposition_missing_child_inventory_not_verified(self):
        l=self.qualifying_correction(); self.dispose(l,"case-2")
        self.assertEqual(self.impact()["dispositions"][0]["link_status"],"not_in_inventory")

    def test_disposition_rejects_historical_action_case(self):
        self.measure()
        self.revoke("source-1",_time(self.end,10))
        l=list(self.l); l[-1]=replace(l[-1],coverage_ref="corrected")
        self.attest("source-3","evidence-3",self.review_digest(l,self.r,D),_time(self.end,10))
        self.replace(receipt="evidence-3",l=l,now=_time(self.end,11))
        self.approve(l,seq=6,now=_time(self.end,12))
        with self.assertRaisesRegex(ValueError,"historical action case"):
            self.dispose(l,"case-2",seq=7,now=_time(self.end,13))

    def test_disposition_tamper_child_rejected(self):
        l=self.qualifying_correction(); out=self.dispose(l,"case-2")
        e=json.loads(self.raw("SELECT entry FROM case_events_v1 WHERE case_id='case-2' AND seq=1")[0][0])
        e["event"]["supersedes"]["case_id"]="forged"
        self.raw("UPDATE case_events_v1 SET entry=? WHERE case_id='case-2' AND seq=1",(json.dumps(e),))
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.store.impact(self.scope,self.regid,self.h,
                {"case-1":("delivery_delay",self.cp,None),"case-2":("delivery_delay",out["successor_checkpoint"],None)},**AN)

    def test_disposition_demo_both_paths(self):
        a=run_rereview_demo(D+timedelta(days=1),changed=True,disposition="qualifying")
        b=run_rereview_demo(D+timedelta(days=1),changed=True,disposition="nonqualifying")
        self.assertEqual((a["status"],a["new_cases"],a["link_status"],a["history"]),
                         ("successor_opened",1,"verified_opening_link",4))
        self.assertEqual((b["status"],b["new_cases"],b["link_status"],b["history"]),
                         ("corrected_screen_not_qualifying",0,"not_applicable",4))
        self.assertTrue(a["historical_frozen"] and b["historical_frozen"])

    def test_disposition_recovery_ticket_cannot_bypass_freeze(self):
        l=self.changed_revision(); self.approve(l)
        base=self.cp
        ticket=self.store.cases.prepare(*self.ident,base,"acknowledge",now=_time(D,13),**AN)
        self.dispose(l)
        with self.assertRaises(ValueError):
            self.store.cases.recover(*self.ident,base,ticket,tenant="demo",roles={"case_recovery"},actor="recovery")
        self.assertEqual(self.summary()["state"],"detected")

    def test_disposition_backdated_rolls_back_successor(self):
        l=self.qualifying_correction()
        with self.assertRaisesRegex(ValueError,"non-monotonic"):
            self.dispose(l,"case-2",now=_time(D,11))
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1 WHERE case_id='case-2'"),[(0,)])


    def prepare_multi(self,l,successor_id="case-2",auth=None):
        if auth is None:
            auth=dict(tenant="demo",roles={"analyst","case_disposition_reviewer"},actor="disposer")
        return self.store.prepare_disposition(*self.ident,self.cp,self.regid,self.h,3,l,self.r,"prepared-disposition",
            successor_id=successor_id,now=_time(D,13),**auth)

    def recover_multi(self,ticket,successor_id="case-2",auth=None,base=None,registry_head=None):
        if auth is None:
            auth=dict(tenant="demo",roles={"analyst","case_recovery"},actor="recovery")
        return self.store.recover_disposition(*self.ident,base or self.cp,self.regid,registry_head or self.h,ticket,
            successor_id=successor_id,**auth)

    def test_multi_prepare_has_no_writes_and_recover_exact_events(self):
        l=self.qualifying_correction()
        before=self.raw("SELECT entry FROM case_events_v1 ORDER BY seq")
        ticket=self.prepare_multi(l)
        self.assertEqual(self.raw("SELECT entry FROM case_events_v1 ORDER BY seq"),before)
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1 WHERE case_id='case-2'"),[(0,)])
        out=self.recover_multi(ticket)
        self.assertEqual(out["status"],"applied")
        self.assertEqual(out["checkpoint"],tuple(ticket["body"]["parent_next"]))
        self.assertEqual(out["successor_checkpoint"],tuple(ticket["body"]["successor_next"]))
        self.assertEqual(json.loads(self.raw("SELECT entry FROM case_events_v1 WHERE case_id='case-1' AND seq=4")[0][0]),ticket["body"]["parent_entry"])
        self.assertEqual(json.loads(self.raw("SELECT entry FROM case_events_v1 WHERE case_id='case-2' AND seq=1")[0][0]),ticket["body"]["successor_entry"])
        self.store=LinkedCaseStore(self.path,*self.keys)
        again=self.recover_multi(ticket)
        self.assertEqual(again["status"],"already_committed")
        self.assertEqual(again["checkpoint"],out["checkpoint"])
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1"),[(5,)])

    def test_multi_nonqualifying_ticket_has_no_child(self):
        l=self.changed_revision(); self.approve(l)
        ticket=self.prepare_multi(l,successor_id=None)
        self.assertIsNone(ticket["body"]["successor_entry"])
        out=self.recover_multi(ticket,successor_id=None)
        self.assertEqual(out["status"],"applied")
        self.assertIsNone(out["successor_checkpoint"])
        self.assertEqual(self.recover_multi(ticket,successor_id=None)["status"],"already_committed")
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1"),[(4,)])

    def child_multi_process(self,ticket,phase):
        import os,sys,subprocess
        journal=Path(self.tmp.name)/"pending-multi.json"
        with journal.open("w",encoding="utf-8") as handle:
            json.dump(dict(ticket=ticket,base=self.cp,registry=self.h),handle)
            handle.flush()
            os.fsync(handle.fileno())
        code="""import json,os,sys
from quality_lab.core_linked_case_store import LinkedCaseStore
from quality_lab.service_quality import Scope
x=json.load(sys.stdin)
with open(x['journal']) as f: intent=json.load(f)
store=LinkedCaseStore(x['path'],*(bytes.fromhex(k) for k in x['keys']))
if x['phase']=='before_commit':
    original=store.cases._insert
    def crash_before_parent(db,case,entry):
        if case.case_id=='case-1':
            os._exit(19)
        return original(db,case,entry)
    store.cases._insert=crash_before_parent
store.recover_disposition(Scope('demo','delivery','support'),'case-1','delivery_delay',tuple(intent['base']),
    'registry',tuple(intent['registry']),intent['ticket'],successor_id='case-2',
    tenant='demo',roles={'analyst','case_recovery'},actor='child-recovery')
os._exit(17)"""
        process=subprocess.run([sys.executable,"-c",code],input=json.dumps(dict(path=str(self.path),journal=str(journal),
            keys=[k.hex() for k in self.keys],phase=phase)),capture_output=True,text=True,timeout=10)
        self.assertEqual(process.returncode,19 if phase=="before_commit" else 17,process.stderr)
        self.store=LinkedCaseStore(self.path,*self.keys)
        return json.loads(journal.read_text())["ticket"]

    def test_multi_actual_process_exit_before_parent_commit(self):
        l=self.qualifying_correction(); ticket=self.prepare_multi(l)
        ticket=self.child_multi_process(ticket,"before_commit")
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1 WHERE case_id='case-2'"),[(0,)])
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1 WHERE case_id='case-1'"),[(3,)])
        self.assertEqual(self.recover_multi(ticket)["status"],"applied")
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1"),[(5,)])

    def test_multi_actual_process_exit_after_commit(self):
        l=self.qualifying_correction(); ticket=self.prepare_multi(l)
        ticket=self.child_multi_process(ticket,"after_commit")
        self.assertEqual(self.recover_multi(ticket)["status"],"already_committed")
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1"),[(5,)])

    def test_multi_rejects_tampering_and_other_child(self):
        l=self.qualifying_correction(); ticket=self.prepare_multi(l)
        forged=json.loads(json.dumps(ticket))
        forged["body"]["successor_entry"]["event"]["baseline_records"]=999
        with self.assertRaisesRegex(ValueError,"invalid disposition recovery ticket"):
            self.recover_multi(forged)
        with self.assertRaisesRegex(ValueError,"invalid disposition recovery ticket"):
            self.recover_multi(ticket,successor_id="case-3")

    def test_multi_rejects_role_and_cross_scope(self):
        l=self.qualifying_correction(); ticket=self.prepare_multi(l)
        for auth in (AN,dict(AN,roles={"case_recovery"}),dict(AN,tenant="other",roles={"analyst","case_recovery"})):
            with self.assertRaises(PermissionError):
                self.recover_multi(ticket,auth=auth)
        from quality_lab.service_quality import Scope
        with self.assertRaisesRegex(ValueError,"invalid disposition recovery ticket"):
            self.store.recover_disposition(Scope("demo","other","support"),"case-1","delivery_delay",self.cp,
                self.regid,self.h,ticket,successor_id="case-2",tenant="demo",roles={"analyst","case_recovery"},actor="recovery")

    def test_multi_preparation_requires_disposition_reviewer(self):
        l=self.qualifying_correction()
        with self.assertRaises(PermissionError):
            self.prepare_multi(l,auth=dict(AN,roles={"analyst","case_recovery"}))

    def test_multi_changed_registry_blocks_first_application(self):
        l=self.qualifying_correction(); ticket=self.prepare_multi(l)
        self.attest("source-4","evidence-4",self.digest,_time(D,13))
        with self.assertRaisesRegex(ValueError,"source head changed"):
            self.recover_multi(ticket)
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1"),[(3,)])

    def test_multi_stale_registry_head_blocks_recovery(self):
        l=self.qualifying_correction(); ticket=self.prepare_multi(l); old=self.h
        self.revoke("source-3",_time(D,14))
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.recover_multi(ticket,registry_head=old)
        with self.assertRaisesRegex(ValueError,"source head changed"):
            self.recover_multi(ticket)

    def test_multi_confirm_commit_after_source_revocation(self):
        l=self.qualifying_correction(); ticket=self.prepare_multi(l)
        self.recover_multi(ticket)
        self.revoke("source-3",_time(D,14))
        out=self.recover_multi(ticket)
        self.assertEqual(out["status"],"already_committed")
        self.assertFalse(out["evidence_current"])
        self.assertEqual(out["evidence_issue"],"revoked_source")
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1"),[(5,)])

    def test_multi_confirm_after_unrelated_registry_advance(self):
        l=self.qualifying_correction(); ticket=self.prepare_multi(l)
        self.recover_multi(ticket)
        self.attest("source-4","evidence-4",self.digest,_time(D,14))
        out=self.recover_multi(ticket)
        self.assertEqual(out["status"],"already_committed")
        self.assertTrue(out["evidence_current"])

    def test_multi_divergent_parent_rejected(self):
        l=self.qualifying_correction(); ticket=self.prepare_multi(l)
        self.store.cases.apply(*self.ident,self.cp,"acknowledge",now=_time(D,13),**AN)
        with self.assertRaisesRegex(ValueError,"diverged"):
            self.recover_multi(ticket)
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1 WHERE case_id='case-2'"),[(0,)])

    def test_multi_divergent_successor_rejected(self):
        l=self.qualifying_correction(); ticket=self.prepare_multi(l)
        self.store.apply_linked(self.scope,"case-2","delivery_delay",empty_checkpoint(),self.regid,self.h,
            "open",l,self.r,D,evidence_id="evidence-3",now=_time(D,13),**AN)
        with self.assertRaisesRegex(ValueError,"diverged"):
            self.recover_multi(ticket)
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1 WHERE case_id='case-1'"),[(3,)])

    def test_multi_partial_truncation_rejected_both_directions(self):
        l=self.qualifying_correction(); ticket=self.prepare_multi(l)
        self.recover_multi(ticket)
        self.raw("DELETE FROM case_events_v1 WHERE case_id='case-2'")
        with self.assertRaisesRegex(ValueError,"diverged"):
            self.recover_multi(ticket)
        self.raw("INSERT INTO case_events_v1 (tenant,service,channel,case_id,seq,entry) VALUES (?,?,?,?,?,?)",
                 ("demo","delivery","support","case-2",1,json.dumps(ticket["body"]["successor_entry"])))
        self.raw("DELETE FROM case_events_v1 WHERE case_id='case-1' AND seq=4")
        with self.assertRaisesRegex(ValueError,"diverged"):
            self.recover_multi(ticket)

    def test_multi_successor_advance_requires_new_trusted_head(self):
        l=self.qualifying_correction(); ticket=self.prepare_multi(l); out=self.recover_multi(ticket)
        self.store.cases.apply(self.scope,"case-2","delivery_delay",out["successor_checkpoint"],"acknowledge",now=_time(D,14),**AN)
        with self.assertRaisesRegex(ValueError,"diverged"):
            self.recover_multi(ticket)

    def test_multi_competing_intents_only_one_commits(self):
        l=self.qualifying_correction()
        a=self.prepare_multi(l,"case-2"); b=self.prepare_multi(l,"case-3")
        self.recover_multi(a)
        with self.assertRaisesRegex(ValueError,"diverged"):
            self.recover_multi(b,"case-3")
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1 WHERE case_id='case-3'"),[(0,)])

    def test_multi_wrong_trusted_base_rejected(self):
        l=self.qualifying_correction(); ticket=self.prepare_multi(l)
        with self.assertRaisesRegex(ValueError,"invalid disposition recovery ticket"):
            self.recover_multi(ticket,base=empty_checkpoint())

    def test_multi_rejects_other_ticket_schema(self):
        l=self.qualifying_correction()
        ticket=self.store.cases.prepare(*self.ident,self.cp,"acknowledge",now=_time(D,13),**AN)
        with self.assertRaisesRegex(ValueError,"invalid disposition recovery ticket"):
            self.recover_multi(ticket)

    def test_multi_demo_roundtrip(self):
        out=run_rereview_demo(D+timedelta(days=1),changed=True,disposition="qualifying",recover=True)
        self.assertEqual((out["first"],out["second"],out["parent_events"],out["child_events"],out["link_status"]),
            ("applied","already_committed",4,1,"verified_opening_link"))

    def test_multi_concurrent_retries_exactly_once(self):
        from concurrent.futures import ThreadPoolExecutor
        l=self.qualifying_correction(); ticket=self.prepare_multi(l)
        with ThreadPoolExecutor(max_workers=2) as executor:
            results=list(executor.map(lambda _: self.recover_multi(ticket),range(2)))
        self.assertEqual(sorted(r["status"] for r in results),["already_committed","applied"])
        self.assertEqual(results[0]["checkpoint"],results[1]["checkpoint"])
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1"),[(5,)])
