import unittest
from datetime import date,timedelta
from secrets import token_bytes
from quality_lab.core_alert_demo import example
from quality_lab.core_case_demo import example_timeline,followup_fixture,_time
from quality_lab.core_case_timeline import CaseTimeline

D=date(2026,12,12)
AN=dict(tenant="demo",roles={"analyst"},actor="analyst")
OWNER=dict(tenant="demo",roles={"case_owner"},actor="owner")
VER=dict(tenant="demo",roles={"analyst","case_verifier"},actor="verifier")
REV=dict(tenant="demo",roles={"case_reviewer"},actor="reviewer")


class CaseTimelineTests(unittest.TestCase):
    def setUp(self):
        self.ledger,self.rows,scope=example(D)
        self.case=CaseTimeline(scope,"case-1","delivery_delay",token_bytes(32))
        self.cp=self.case.checkpoint()

    def open(self):
        self.cp=self.case.open(self.ledger,self.rows,D,now=_time(D,9),checkpoint=self.cp,**AN)

    def assign(self):
        self.open()
        self.cp=self.case.acknowledge(now=_time(D,11),checkpoint=self.cp,**AN)
        self.cp=self.case.assign("owner","action",now=_time(D,13),checkpoint=self.cp,**AN)

    def implement(self):
        self.assign()
        self.cp=self.case.implement("ref",now=_time(D+timedelta(days=1),13),checkpoint=self.cp,**OWNER)

    def measure(self,kind="decrease",actor=VER):
        l,r,end=followup_fixture(D,kind=kind)
        self.cp=self.case.measure(l,r,now=_time(end,9),checkpoint=self.cp,**actor)

    def summary(self):
        return self.case.summary(checkpoint=self.cp,**AN)

    def test_complete_demo(self):
        s=example_timeline(D+timedelta(days=10))
        self.assertEqual(s["state"],"reviewed_closed")
        self.assertEqual((s["response_hours"],s["assignment_to_implementation_hours"],s["detection_to_closure_hours"]),(2,24,218))
        self.assertEqual((s["baseline_records"],s["baseline_transactions"],s["followup_records"],s["followup_transactions"]),(8,700,2,700))
        self.assertEqual((s["baseline_rate"],s["followup_rate"],s["delta_per_1000"]),(11.43,2.86,-8.57))
        self.assertEqual([x["event"] for x in s["stage_log"]],["detected","acknowledged","assigned","implemented","measured","closed"])
        self.assertFalse(s["auto_action"])
        self.assertFalse(s["causality_established"])
        self.assertTrue(s["synthetic"])
        self.assertNotIn("demo-owner",str(s))

    def test_increase(self):
        s=example_timeline(D+timedelta(days=10),followup="increase")
        self.assertEqual((s["state"],s["followup_rate"],s["outcome"]),("needs_followup",14.29,"observed_increase"))
        self.assertIsNone(s["detection_to_closure_hours"])

    def test_unchanged(self):
        s=example_timeline(D+timedelta(days=10),followup="unchanged")
        self.assertEqual((s["state"],s["outcome"],s["delta_per_1000"]),("needs_followup","unchanged",0))

    def test_missing_followup_retry(self):
        self.implement()
        self.measure(kind="missing")
        self.assertEqual(self.summary()["state"],"implemented")
        self.assertIsNone(self.summary()["followup_rate"])
        self.assertEqual(self.summary()["stage_log"][-1]["event"],"measurement_blocked")
        self.measure()
        self.assertEqual(self.summary()["state"],"measured")

    def test_incomplete_screen(self):
        self.assertEqual(example_timeline(D+timedelta(days=10),complete=False)["state"],"screening_blocked")
        self.ledger=self.ledger[:-1]
        with self.assertRaisesRegex(ValueError,"no evidence-linked"):
            self.open()
        self.assertEqual(self.summary()["state"],"not_opened")

    def test_volume_not_candidate(self):
        self.ledger,self.rows,_=example(D,"volume")
        with self.assertRaisesRegex(ValueError,"no evidence-linked"):
            self.open()

    def test_auth_before_input(self):
        with self.assertRaises(PermissionError):
            self.case.open(None,None,D,now=_time(D,9),checkpoint=self.cp,**dict(AN,tenant="other"))
        with self.assertRaises(PermissionError):
            self.case.summary(checkpoint=self.cp,**dict(AN,roles={"viewer"}))

    def test_wrong_transition(self):
        with self.assertRaisesRegex(ValueError,"transition"):
            self.case.acknowledge(now=_time(D,9),checkpoint=self.cp,**AN)

    def test_duplicate_open(self):
        self.open()
        with self.assertRaisesRegex(ValueError,"already exists"):
            self.open()

    def test_stale_checkpoint(self):
        old=self.cp
        self.open()
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.case.acknowledge(now=_time(D,11),checkpoint=old,**AN)

    def test_tamper(self):
        self.open()
        self.case._chain.entries[0]["event"]["baseline_records"]=999
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.summary()

    def test_truncation(self):
        self.assign()
        self.case._chain.entries.pop()
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.summary()

    def test_owner_mismatch(self):
        self.assign()
        with self.assertRaises(PermissionError):
            self.case.implement("ref",now=_time(D+timedelta(days=1),13),checkpoint=self.cp,**dict(OWNER,actor="other"))

    def test_self_assignment(self):
        self.open()
        self.cp=self.case.acknowledge(now=_time(D,11),checkpoint=self.cp,**AN)
        with self.assertRaisesRegex(ValueError,"distinct owner"):
            self.case.assign("analyst","action",now=_time(D,13),checkpoint=self.cp,**AN)

    def test_self_verification(self):
        self.implement()
        with self.assertRaises(PermissionError):
            self.measure(actor=dict(VER,actor="owner"))

    def test_measurement_needs_analyst_role(self):
        self.implement()
        with self.assertRaises(PermissionError):
            self.measure(actor=dict(VER,roles={"case_verifier"}))

    def test_early_measure(self):
        self.implement()
        with self.assertRaisesRegex(ValueError,"seven completed"):
            self.case.measure(None,None,now=_time(D+timedelta(days=8),23),checkpoint=self.cp,**VER)

    def test_nonmonotonic(self):
        self.open()
        with self.assertRaisesRegex(ValueError,"non-monotonic"):
            self.case.acknowledge(now=_time(D,8),checkpoint=self.cp,**AN)

    def test_close_without_measure(self):
        self.implement()
        with self.assertRaisesRegex(ValueError,"transition"):
            self.case.close("decision",now=_time(D+timedelta(days=9),11),checkpoint=self.cp,**REV)

    def test_no_close_for_increase(self):
        self.implement(); self.measure("increase")
        with self.assertRaisesRegex(ValueError,"transition"):
            self.case.close("decision",now=_time(D+timedelta(days=9),11),checkpoint=self.cp,**REV)

    def test_verifier_or_owner_cannot_close(self):
        self.implement(); self.measure()
        for actor in ("owner","verifier"):
            with self.assertRaises(PermissionError):
                self.case.close("decision",now=_time(D+timedelta(days=9),11),checkpoint=self.cp,**dict(REV,actor=actor))
        with self.assertRaisesRegex(ValueError,"reference"):
            self.case.close("",now=_time(D+timedelta(days=9),11),checkpoint=self.cp,**REV)

    def test_followup_preserves_overlap(self):
        l,r,_=followup_fixture(D)
        expected=[x for x in self.ledger if x.day>=D-timedelta(days=5)]
        self.assertEqual(l[:5],expected)
        self.assertTrue(all(x in r for x in self.rows if x["published_at"][:10]>=str(D-timedelta(days=5))))

    def test_taxonomy_allows_other_known_category(self):
        scope=self.case.scope
        self.case=CaseTimeline(scope,"case-2","delivery_delay",token_bytes(32),categories={"delivery_delay","billing"})
        self.cp=self.case.checkpoint()
        self.rows[0]=dict(self.rows[0],category="billing")
        self.open()
        self.assertEqual(self.summary()["baseline_records"],8)

    def test_invalid_taxonomy(self):
        with self.assertRaisesRegex(ValueError,"taxonomy"):
            CaseTimeline(self.case.scope,"case","delivery_delay",token_bytes(32),categories={"billing"})
