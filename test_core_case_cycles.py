import unittest
from datetime import timedelta
from secrets import token_bytes
from quality_lab.core_alert_demo import example
from quality_lab.core_case_timeline import CaseTimeline,MAX_CYCLES
from quality_lab.core_case_demo import _time,followup_fixture,next_cycle_fixture,example_repeated_timeline
from datetime import date

D=date(2026,12,2)
AN=dict(tenant="demo",roles={"analyst"},actor="analyst")
OWNER=dict(tenant="demo",roles={"case_owner"},actor="owner")
VER=dict(tenant="demo",roles={"analyst","case_verifier"},actor="verifier")
REV=dict(tenant="demo",roles={"case_reviewer"},actor="reviewer")


class RepeatedCaseTests(unittest.TestCase):
    def setUp(self):
        self.l,self.r,scope=example(D)
        self.case=CaseTimeline(scope,"repeat-case","delivery_delay",token_bytes(32))
        self.cp=self.case.open(self.l,self.r,D,now=_time(D,9),checkpoint=self.case.checkpoint(),**AN)
        self.cp=self.case.acknowledge(now=_time(D,11),checkpoint=self.cp,**AN)
        self.cp=self.case.assign("owner","action-1",now=_time(D,13),checkpoint=self.cp,**AN)
        self.cp=self.case.implement("implementation-1",now=_time(D+timedelta(days=1),13),checkpoint=self.cp,**OWNER)
        self.l,self.r,self.end=followup_fixture(D,kind="increase")
        self.cp=self.case.measure(self.l,self.r,now=_time(self.end,9),checkpoint=self.cp,**VER)

    def summary(self):
        return self.case.summary(checkpoint=self.cp,**AN)

    def reassign(self,cycle=2,owner="owner",action=None,reason="revision",auth=AN):
        self.cp=self.case.reassign(owner,action or f"action-{cycle}",reason,now=_time(self.end,11),checkpoint=self.cp,**auth)

    def implement(self,cycle=2,owner=OWNER,reference=None):
        self.implemented=self.end+timedelta(days=1)
        self.cp=self.case.implement(reference or f"implementation-{cycle}",now=_time(self.implemented,11),checkpoint=self.cp,**owner)

    def measure(self,count=3,transactions=100,missing=False,auth=VER):
        l,r,end=next_cycle_fixture(self.l,self.r,self.implemented,count=count,transactions=transactions,missing=missing)
        self.cp=self.case.measure(l,r,now=_time(end,9),checkpoint=self.cp,**auth)
        if not missing:
            self.l,self.r=l,r
        self.end=end

    def test_repeat_decrease_and_closure(self):
        s=example_repeated_timeline(D+timedelta(days=20))
        self.assertEqual(s["state"],"reviewed_closed")
        self.assertEqual(s["completed_cycles"],2)
        self.assertEqual(s["latest_measurement_cycle"],2)
        self.assertEqual([x["followup_rate"] for x in s["cycles"]],[14.29,4.29])
        self.assertEqual((s["baseline_rate"],s["delta_per_1000"],s["step_delta_per_1000"]),(11.43,-7.14,-10.0))
        self.assertEqual(s["cycles"][0]["state"],"needs_followup")
        self.assertEqual(s["cycles"][1]["state"],"reviewed_closed")
        self.assertFalse(s["auto_action"])
        self.assertFalse(s["causality_established"])
        self.assertNotIn("demo-owner",str(s))
        self.assertLessEqual(s["cycles"][0]["followup_end"],s["cycles"][1]["followup_start"])

    def test_partial_recovery_not_closable(self):
        s=example_repeated_timeline(D+timedelta(days=20),second_count=9)
        self.assertEqual(s["state"],"needs_followup")
        self.assertEqual((s["followup_rate"],s["step_delta_per_1000"],s["delta_per_1000"]),(12.86,-1.43,1.43))
        self.assertTrue(s["retry_available"])
        self.assertIsNone(s["detection_to_closure_hours"])

    def test_unchanged_against_original_not_closable(self):
        s=example_repeated_timeline(D+timedelta(days=20),second_count=8)
        self.assertEqual(s["state"],"needs_followup")
        self.assertEqual(s["outcome"],"unchanged")
        self.assertEqual(s["step_outcome"],"observed_decrease")

    def test_further_worsening(self):
        s=example_repeated_timeline(D+timedelta(days=20),second_count=11)
        self.assertEqual(s["state"],"needs_followup")
        self.assertEqual(s["step_outcome"],"observed_increase")

    def test_exposure_adjustment(self):
        s=example_repeated_timeline(D+timedelta(days=20),second_count=14,second_transactions=200)
        self.assertEqual(s["state"],"reviewed_closed")
        self.assertEqual((s["followup_records"],s["followup_transactions"],s["followup_rate"]),(14,1400,10.0))

    def test_missing_second_measurement_no_closure(self):
        s=example_repeated_timeline(D+timedelta(days=20),missing=True)
        self.assertEqual(s["state"],"implemented")
        self.assertEqual(s["latest_measurement_cycle"],1)
        self.assertEqual(s["completed_cycles"],1)
        self.assertNotIn("followup_rate",s["cycles"][1])
        self.assertEqual(s["cycles"][1]["blocked_measurements"],1)
        self.assertFalse(s["retry_available"])

    def test_retry_missing_same_cycle(self):
        self.reassign(); self.implement()
        self.measure(missing=True)
        self.measure()
        s=self.summary()
        self.assertEqual(s["state"],"measured")
        self.assertEqual(s["completed_cycles"],2)
        self.assertEqual(s["cycles"][1]["blocked_measurements"],1)

    def test_new_assignment_does_not_return_negative_duration(self):
        self.reassign()
        s=self.summary()
        self.assertIsNone(s["assignment_to_implementation_hours"])
        self.assertEqual(s["latest_measurement_cycle"],1)
        self.assertEqual(s["cycles"][1]["state"],"assigned")

    def test_no_reassign_until_verified(self):
        self.reassign(); self.implement()
        with self.assertRaisesRegex(ValueError,"transition"):
            self.reassign(cycle=3)

    def test_no_reassign_when_measured(self):
        self.reassign(); self.implement(); self.measure()
        with self.assertRaisesRegex(ValueError,"transition"):
            self.reassign(cycle=3)

    def test_duplicate_action(self):
        with self.assertRaisesRegex(ValueError,"already used"):
            self.reassign(action="action-1")
        self.assertEqual(len(self.summary()["cycles"]),1)

    def test_duplicate_implementation(self):
        self.reassign()
        with self.assertRaisesRegex(ValueError,"already used"):
            self.implement(reference="implementation-1")

    def test_missing_revision_ref(self):
        with self.assertRaisesRegex(ValueError,"references"):
            self.reassign(reason="")

    def test_wrong_tenant(self):
        with self.assertRaises(PermissionError):
            self.reassign(auth=dict(AN,tenant="other"))

    def test_unauthorized_role(self):
        with self.assertRaises(PermissionError):
            self.reassign(auth=dict(AN,roles={"viewer"}))

    def test_previous_verifier_not_owner(self):
        with self.assertRaises(PermissionError):
            self.reassign(owner="verifier")

    def test_previous_owner_not_verifier_even_with_new_owner(self):
        self.reassign(owner="owner2")
        self.implement(owner=dict(OWNER,actor="owner2"))
        with self.assertRaises(PermissionError):
            self.measure(auth=dict(VER,actor="owner"))

    def test_prior_owner_and_verifier_not_closure_reviewer(self):
        self.reassign(owner="owner2"); self.implement(owner=dict(OWNER,actor="owner2"))
        self.measure(auth=dict(VER,actor="verifier2"))
        for actor in ("owner","owner2","verifier","verifier2"):
            with self.assertRaises(PermissionError):
                self.case.close("decision",now=_time(self.end,11),checkpoint=self.cp,**dict(REV,actor=actor))
        self.cp=self.case.close("decision",now=_time(self.end,11),checkpoint=self.cp,**REV)
        self.assertEqual(self.summary()["state"],"reviewed_closed")

    def test_old_implementation_window_cannot_be_reused(self):
        self.reassign(); self.implement()
        with self.assertRaisesRegex(ValueError,"seven completed"):
            self.case.measure(self.l,self.r,now=_time(self.implemented,12),checkpoint=self.cp,**VER)
        end=self.implemented+timedelta(days=8)
        self.cp=self.case.measure(self.l,self.r,now=_time(end,9),checkpoint=self.cp,**VER)
        self.assertEqual(self.summary()["state"],"implemented")

    def test_stale_checkpoint_reassign(self):
        cp=self.cp
        self.reassign()
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.case.reassign("owner","action-3","rev",now=_time(self.end,12),checkpoint=cp,**AN)

    def test_cycle_limit_requires_separate_review(self):
        for cycle in range(2,MAX_CYCLES+1):
            self.reassign(cycle=cycle); self.implement(cycle=cycle); self.measure(count=10)
        s=self.summary()
        self.assertEqual(s["completed_cycles"],MAX_CYCLES)
        self.assertEqual(s["state"],"needs_followup")
        self.assertFalse(s["retry_available"])
        with self.assertRaisesRegex(ValueError,"cycle limit"):
            self.reassign(cycle=MAX_CYCLES+1)

    def test_next_fixture_retains_previous_overlap(self):
        self.reassign(); self.implement()
        l,r,end=next_cycle_fixture(self.l,self.r,self.implemented)
        start=end-timedelta(days=14)
        prior=[x for x in self.l if x.day>=start]
        self.assertTrue(prior)
        self.assertTrue(all(x in l for x in prior))
        self.assertTrue(all(x in r for x in self.r if x["published_at"][:10]>=str(start)))
