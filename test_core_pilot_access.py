import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from quality_lab.core_membership import Membership
from quality_lab.core_pilot_access import PilotEntry, PilotGrant, PilotBatch, plan_binding, run_pilot_authorized
from quality_lab.core_pilot_demo import fixture


class PilotAccessTests(unittest.TestCase):
    def setUp(self):
        self.plan,self.coverage,self.survey,end=fixture("retail")
        self.other,self.other_coverage,self.other_survey,_=fixture("government")
        self.now=datetime.combine(end,datetime.min.time(),timezone.utc)
        self.entry=PilotEntry("pilot-a",1,self.plan)
        self.other_entry=PilotEntry("pilot-b",1,self.other)
        self.member=Membership("analyst-a",self.plan.scope.tenant,
                               frozenset({"analyst"}),self.now+timedelta(hours=1))
        self.grant=PilotGrant("analyst-a","pilot-a",plan_binding(self.entry),
                              self.now-timedelta(days=1),self.now+timedelta(hours=1))
        self.batch=PilotBatch(tuple(self.coverage),tuple(self.survey))
        self.events=[]
        self.reads=[]
        self.key=b"x"*32

    def read(self,entry):
        self.reads.append(entry)
        return self.batch

    def run_adapter(self,**kw):
        args=dict(principal="analyst-a",pilot_id="pilot-a",now=self.now,
                  memberships=[self.member],registry=[self.entry,self.other_entry],
                  grants=[self.grant],read_aggregates=self.read,
                  audit_sink=self.events.append,audit_key=self.key)
        args.update(kw)
        return run_pilot_authorized(**args)

    def deny(self,**kw):
        self.events.clear()
        self.reads.clear()
        with self.assertRaisesRegex(PermissionError,"pilot access denied"):
            self.run_adapter(**kw)
        self.assertEqual(self.reads,[])
        self.assertEqual([e["outcome"] for e in self.events],["attempt","denied"])

    def test_valid_read_from_trusted_registry(self):
        r=self.run_adapter()
        self.assertEqual(self.reads,[self.entry])
        self.assertEqual(r["before"]["survey"]["valid"],1260)
        self.assertFalse(r["approved"])
        self.assertEqual([e["outcome"] for e in self.events],
                         ["attempt","authorized","completed"])

    def test_no_membership_or_viewer(self):
        self.deny(memberships=[])
        self.deny(memberships=[replace(self.member,roles=frozenset({"viewer"}))])

    def test_expired_or_revoked_membership_and_duplicates(self):
        self.deny(memberships=[replace(self.member,expires_at=self.now)])
        self.deny(memberships=[replace(self.member,revoked=True)])
        self.deny(memberships=[self.member,self.member])

    def test_tenant_membership_alone_not_enough(self):
        self.deny(grants=[])
        self.deny(pilot_id="pilot-b",memberships=[self.member,
                   replace(self.member,tenant=self.other.scope.tenant)])

    def test_wrong_principal_and_unknown_pilot(self):
        self.deny(principal="analyst-b")
        self.deny(pilot_id="unknown")
        self.deny(principal="")

    def test_grant_expiry_inclusive_start_exclusive_end(self):
        self.deny(grants=[replace(self.grant,expires_at=self.now)])
        self.deny(grants=[replace(self.grant,not_before=self.now+timedelta(seconds=1))])
        r=self.run_adapter(grants=[replace(self.grant,not_before=self.now)])
        self.assertTrue(r["synthetic"])

    def test_grant_revocation_and_wrong_purpose(self):
        self.deny(grants=[replace(self.grant,revoked=True)])
        self.deny(grants=[replace(self.grant,purpose="field_collection")])

    def test_naive_grant_datetime_rejected(self):
        self.deny(grants=[replace(self.grant,expires_at=self.grant.expires_at.replace(tzinfo=None))])

    def test_ambiguous_registry_or_grant_rejected(self):
        self.deny(registry=[self.entry,self.entry])
        self.deny(grants=[self.grant,self.grant])

    def test_disabled_or_real_registry(self):
        self.deny(registry=[replace(self.entry,enabled=False)])
        self.deny(registry=[replace(self.entry,plan=replace(self.plan,synthetic=False))])

    def test_old_grant_cannot_read_changed_revision(self):
        self.deny(registry=[replace(self.entry,revision=2)])

    def test_same_revision_plan_change_also_invalidates_binding(self):
        for plan in (replace(self.plan,scope=replace(self.plan.scope,service="other")),
                     replace(self.plan,scope=replace(self.plan.scope,channel="other")),
                     replace(self.plan,start=self.plan.start+timedelta(days=1)),
                     replace(self.plan,strata=("assisted","standard"))):
            self.deny(registry=[replace(self.entry,plan=plan)])

    def test_grant_binding_is_not_cross_pilot(self):
        other=replace(self.entry,pilot_id="pilot-other")
        g=replace(self.grant,pilot_id=other.pilot_id)
        self.deny(pilot_id=other.pilot_id,registry=[other],grants=[g])

    def test_revocation_rechecked_per_request(self):
        self.run_adapter()
        self.deny(grants=[replace(self.grant,revoked=True)])

    def test_foreign_provider_data_blocked(self):
        foreign=replace(self.coverage[0],scope=self.other.scope)
        self.batch=replace(self.batch,coverage=(foreign,)+self.batch.coverage[1:])
        with self.assertRaisesRegex(RuntimeError,"pilot read or measurement failed"):
            self.run_adapter()
        self.assertEqual([e["outcome"] for e in self.events],["attempt","authorized","error"])

    def test_wrong_channel_and_foreign_survey_blocked(self):
        for scope in (self.other.scope,replace(self.plan.scope,channel="wrong")):
            self.batch=PilotBatch(tuple(self.coverage),(replace(self.survey[0],scope=scope),)+tuple(self.survey[1:]))
            with self.assertRaises(RuntimeError):
                self.run_adapter()

    def test_non_synthetic_or_oversized_batch(self):
        for b in (replace(self.batch,synthetic=False),
                  replace(self.batch,coverage=(replace(self.coverage[0],synthetic=False),)+self.batch.coverage[1:]),
                  replace(self.batch,coverage=self.batch.coverage+(self.coverage[0],)),
                  replace(self.batch,survey=list(self.batch.survey))):
            self.batch=b
            with self.assertRaises(RuntimeError):
                self.run_adapter()

    def test_outside_plan_row_rejected(self):
        self.batch=replace(self.batch,survey=(replace(self.survey[0],day=self.plan.start-timedelta(days=1)),)+self.batch.survey[1:])
        with self.assertRaises(RuntimeError):
            self.run_adapter()

    def test_no_provider_read_if_first_audit_fails(self):
        def bad(event):
            raise OSError("sink unavailable")
        with self.assertRaises(OSError):
            self.run_adapter(audit_sink=bad)
        self.assertFalse(self.reads)

    def test_authorized_audit_precedes_read_and_failure_blocks_delivery(self):
        def sink(event):
            if event["outcome"]=="authorized":
                raise OSError("sink unavailable")
            self.events.append(event)
        with self.assertRaises(OSError):
            self.run_adapter(audit_sink=sink)
        self.assertFalse(self.reads)

    def test_completed_audit_failure_blocks_result(self):
        def sink(event):
            if event["outcome"]=="completed":
                raise OSError("sink unavailable")
            self.events.append(event)
        with self.assertRaises(OSError):
            self.run_adapter(audit_sink=sink)
        self.assertEqual(self.reads,[self.entry])

    def test_pseudonymous_audit_no_details_or_raw_provider_error(self):
        def bad(entry):
            raise ValueError("raw secret reference abc")
        with self.assertRaisesRegex(RuntimeError,"pilot read or measurement failed") as cm:
            self.run_adapter(read_aggregates=bad)
        self.assertNotIn("raw secret",str(cm.exception))
        self.assertEqual(self.events[-1]["outcome"],"error")
        for e in self.events:
            self.assertEqual(set(e),{"principal_token","pilot_token","timestamp","action","outcome"})
            self.assertEqual(len(e["pilot_token"]),64)
            self.assertNotIn("analyst-a",str(e))
            self.assertNotIn("pilot-a",str(e))
            self.assertNotIn("secret",str(e))

    def test_audit_key_and_trusted_time_required(self):
        for kw in (dict(audit_key=b"short"),dict(now=self.now.replace(tzinfo=None))):
            with self.assertRaises(ValueError):
                self.run_adapter(**kw)
        self.assertFalse(self.reads)
        self.assertFalse(self.events)

    def test_same_pseudonym_stable_across_requests_and_key_separated(self):
        self.run_adapter()
        token=self.events[-1]["principal_token"]
        self.run_adapter()
        self.assertEqual(token,self.events[-1]["principal_token"])
        self.run_adapter(audit_key=b"y"*32)
        self.assertNotEqual(token,self.events[-1]["principal_token"])


if __name__=="__main__":
    unittest.main()
