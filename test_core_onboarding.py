"""Actual signed requests, SQLite boundaries, and local risk execution."""
import sqlite3
import unittest
from datetime import datetime,timedelta,timezone

from cryptography.hazmat.primitives.asymmetric import rsa
from quality_lab.core_onboarding_demo import (DemoLab,records,OPERATOR,OWNER,ANALYST,APPROVER,REVIEWER,VIEWER,TENANT,SERVICE,SOURCE,PILOT)

class OnboardingTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,24,10,tzinfo=timezone.utc)
        self.lab=DemoLab(clock=lambda:self.now)
        self.addCleanup(self.lab.close)
        self.a=self.lab.api
        self.t=self.lab.token
        self.lab.provision()

    def ingest(self,rows=None):
        return self.a.ingest(self.t(ANALYST),TENANT,SERVICE,PILOT,SOURCE,records() if rows is None else rows)

    def run_review(self):
        return self.a.analyze(self.t(ANALYST),TENANT,SERVICE,PILOT,"support")

    def report(self,role=VIEWER):
        return self.a.report(self.t(role),TENANT,SERVICE)

    def active(self):
        self.lab.start()
        self.ingest()

    def test_intake_gate_blocks_inconsistent_profile(self):
        self.a.approve_source(self.t(APPROVER),TENANT,SERVICE,SOURCE)
        self.assertTrue(self.a.intake_readiness(self.t(OWNER),TENANT,SERVICE)["lab_ready"])
        self.a.save_profile(self.t(OWNER),TENANT,"منشأة","SA","food",2)
        self.assertIn("branch_count_mismatch",self.a.intake_readiness(self.t(OWNER),TENANT,SERVICE)["issues"])
        with self.assertRaises(PermissionError):
            self.a.start_pilot(self.t(OWNER),TENANT,SERVICE,PILOT,14)
        self.a.add_branch(self.t(OWNER),TENANT,"b2","فرع ثان")
        with self.assertRaises(PermissionError):
            self.a.start_pilot(self.t(OWNER),TENANT,SERVICE,PILOT,14)
        self.a.set_branch_city(self.t(OWNER),TENANT,"b2","جدة")
        self.a.start_pilot(self.t(OWNER),TENANT,SERVICE,PILOT,14)

    def test_branch_city_persistence(self):
        self.a.set_branch_city(self.t(OWNER),TENANT,"branch-1","الرياض")
        self.assertEqual(self.lab.reopen().branch_cities(self.t(OWNER),TENANT),[("branch-1","الرياض")])
        with self.assertRaises(PermissionError):
            self.a.set_branch_city(self.t(ANALYST),TENANT,"branch-1","جدة")
        with self.assertRaises(PermissionError):
            self.a.set_branch_city(self.t(OWNER),TENANT,"missing","جدة")

    def test_atomic_branch_import(self):
        token=self.t(OWNER)
        rows=(("b2","العليا"),("b3","النرجس"))
        self.assertEqual(self.a.import_branches(token,TENANT,rows),2)
        self.assertEqual(self.a.import_branches(token,TENANT,rows),0)
        with self.assertRaises(ValueError):
            self.a.import_branches(token,TENANT,(("b4","الروضة"),("b2","اسم مختلف")))
        self.assertEqual(self.a.import_branches(token,TENANT,(("b4","الروضة"),)),1)
        with self.assertRaises(ValueError):
            self.a.import_branches(token,TENANT,(("b5","فرع"),("b5","فرع")))
        with self.assertRaises(PermissionError):
            self.a.import_branches(self.t(ANALYST),TENANT,rows)

    def test_authenticated_profile_persistence(self):
        self.assertIsNotNone(self.a.read_profile(self.t(OWNER),TENANT))
        saved=self.a.save_profile(self.t(OWNER),TENANT,"منشأة تجريبية","SA","food",1)
        self.assertEqual(self.lab.reopen().read_profile(self.t(OWNER),TENANT),saved)
        with self.assertRaises(PermissionError):
            self.a.read_profile(self.t(ANALYST),TENANT)
        with self.assertRaises(PermissionError):
            self.a.save_profile(self.t(ANALYST),TENANT,"غير مصرح","SA","food",1)
        with self.assertRaises(ValueError):
            self.a.save_profile(self.t(OWNER),TENANT,"منشأة","SA","food",0)
        self.assertEqual(self.a.read_profile(self.t(OWNER),TENANT),saved)

    def test_complete_lifecycle_persisted(self):
        self.active()
        outcome=self.run_review()
        self.assertEqual(outcome["accepted"],5)
        self.assertEqual(outcome["legacy_missing"],5)
        self.assertEqual(outcome["local_arms"],["legacy_structured","candidate_text"])
        self.assertEqual(outcome["candidate"]["candidates"],[dict(issue="delivery_delay",distinct_author_tokens=5,tier="orange")])
        self.assertFalse(outcome["release_authorized"])
        self.assertEqual(self.run_review(),outcome)
        alert=self.report()["alerts"][0][0]
        self.a.record_action(self.t(ANALYST),TENANT,SERVICE,alert,"مراجعة طلبات التوصيل","synthetic-action-ref")
        self.a.verify_action(self.t(REVIEWER),TENANT,SERVICE,alert,5,2,"synthetic-outcome-ref")
        self.assertEqual(self.report()["reviewed"],1)
        self.assertIn('"observed_change":-3',self.report()["alerts"][0][-1])
        self.assertIn('"causal_effect_established":false',self.report()["alerts"][0][-1])
        self.assertEqual(self.lab.reopen().report(self.t(VIEWER),TENANT,SERVICE),self.report())
        self.a.end_pilot(self.t(OWNER),TENANT,SERVICE,PILOT)
        with self.assertRaises(PermissionError):self.ingest()

    def test_snapshot_restores_review_and_isolation(self):
        self.active()
        self.run_review()
        aid=self.report()["alerts"][0][0]
        self.a.record_action(self.t(ANALYST),TENANT,SERVICE,aid,"review","synthetic-action")
        self.a.verify_action(self.t(REVIEWER),TENANT,SERVICE,aid,5,2,"synthetic-review")
        restored=self.lab.restore_snapshot()
        self.assertEqual(restored.report(self.t(VIEWER),TENANT,SERVICE),self.report())
        self.assertEqual(restored.read_profile(self.t(OWNER),TENANT),self.a.read_profile(self.t(OWNER),TENANT))
        with self.assertRaises(PermissionError):
            restored.report(self.t(VIEWER),"pilot-demo-other",SERVICE)
        self.a.assign(self.t(OWNER),TENANT,SERVICE,VIEWER,"viewer",False)
        with self.assertRaises(PermissionError):self.report()
        with self.assertRaises(PermissionError):
            restored.report(self.t(VIEWER),TENANT,SERVICE)
        with self.assertRaises(PermissionError):
            restored.source_scope(self.t(VIEWER),TENANT,SERVICE)
        self.assertFalse(hasattr(restored,"ingest"))
        self.assertFalse(hasattr(restored,"assign"))

    def test_requires_source_approval_and_roles(self):
        with self.assertRaises(PermissionError):self.a.start_pilot(self.t(OWNER),TENANT,SERVICE,PILOT,14)
        with self.assertRaises(PermissionError):self.a.approve_source(self.t(OWNER),TENANT,SERVICE,SOURCE)
        self.a.approve_source(self.t(APPROVER),TENANT,SERVICE,SOURCE)
        self.a.assign(self.t(OWNER),TENANT,SERVICE,REVIEWER,"reviewer",False)
        self.a.assign(self.t(OWNER),TENANT,SERVICE,ANALYST,"reviewer")
        with self.assertRaises(PermissionError):self.a.start_pilot(self.t(OWNER),TENANT,SERVICE,PILOT,14)

    def test_isolation_service_and_tenant(self):
        self.active()
        second="pilot-demo-other"
        owner2="synthetic-owner-other"
        analyst2="synthetic-analyst-other"
        for principal in (owner2,analyst2):self.a.register_identity(self.t(OPERATOR),principal)
        self.lab.provision(second,owner2,analyst2)
        self.lab.start(second,owner2)
        self.a.ingest(self.t(analyst2),second,SERVICE,PILOT,SOURCE,records(("secret synthetic sibling",)))
        self.a.add_service(self.t(OWNER),TENANT,"dept-1","sibling","خدمة ثانية")
        for tenant,service in ((second,SERVICE),(TENANT,"sibling")):
            with self.assertRaises(PermissionError):self.a.report(self.t(ANALYST),tenant,service)
            with self.assertRaises(PermissionError):self.a.analyze(self.t(ANALYST),tenant,service,PILOT,"support")
        self.assertEqual(self.run_review()["accepted"],5)
        self.assertEqual(self.a.report(self.t(owner2),second,SERVICE)["runs"],[])
        with self.assertRaises(PermissionError):self.a.add_branch(self.t(OWNER),second,"x","x")

    def test_csv_import_atomic_and_authorized(self):
        self.lab.start()
        def upload(body):
            return self.a.ingest_csv(self.t(ANALYST),TENANT,SERVICE,PILOT,SOURCE,body.encode("utf-8"))
        header="id,author,text,synthetic\n"
        row="csv-1,synthetic-author-1,طلبي ما وصل,true\n"
        self.assertEqual(upload(header+row),1)
        self.assertEqual(upload(header+row),0)
        for bad in ("wrong\n",header+row.replace("true","false"),header):
            with self.assertRaises(ValueError):upload(bad)
        new="csv-2,synthetic-author-2,تأخر الطلب,true\n"
        with self.assertRaises(ValueError):
            upload(header+new+row.replace("طلبي ما وصل","نص مختلف"))
        self.assertEqual(upload(header+new),1)
        self.a.revoke_source(self.t(APPROVER),TENANT,SERVICE,SOURCE)
        with self.assertRaises(PermissionError):upload(header+row)

    def test_idempotence_and_atomic_conflict(self):
        self.active()
        self.assertEqual(self.ingest(),0)
        conflict=records(("changed",))[0]
        with self.assertRaises(ValueError):self.ingest(records(("new",),8)+(conflict,))
        self.assertEqual(self.run_review()["accepted"],5)
        with self.assertRaises(ValueError):self.ingest((dict(records(("x",),8)[0],synthetic=False),))

    def test_source_scope_is_authorized_and_tracks_revocation(self):
        self.active()
        rows=self.a.source_scope(self.t(OWNER),TENANT,SERVICE)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["source"],SOURCE)
        self.assertEqual(rows[0]["branch"],"branch-1")
        self.assertEqual(rows[0]["department"],"dept-1")
        self.assertEqual(rows[0]["city"],"الرياض")
        self.assertEqual(rows[0]["status"],"approved")
        with self.assertRaises(PermissionError):
            self.a.source_scope(self.t(ANALYST),"pilot-demo-other",SERVICE)
        self.a.revoke_source(self.t(APPROVER),TENANT,SERVICE,SOURCE)
        self.assertEqual(self.a.source_scope(self.t(OWNER),TENANT,SERVICE)[0]["status"],"revoked")

    def test_continuous_readiness_preserves_history(self):
        self.active()
        original=self.run_review()
        history=self.report()
        self.a.save_profile(self.t(OWNER),TENANT,"منشأة","SA","food",2)
        with self.assertRaises(PermissionError):self.ingest()
        with self.assertRaises(PermissionError):self.run_review()
        self.assertEqual(self.report(),history)
        self.a.save_profile(self.t(OWNER),TENANT,"منشأة","SA","food",1)
        self.assertEqual(self.ingest(),0)
        self.assertEqual(self.run_review(),original)

    def test_revocation_and_expiry(self):
        self.active()
        self.run_review()
        self.a.revoke_source(self.t(APPROVER),TENANT,SERVICE,SOURCE)
        with self.assertRaises(PermissionError):self.ingest()
        with self.assertRaises(PermissionError):self.run_review()
        self.a.assign(self.t(OWNER),TENANT,SERVICE,VIEWER,"viewer",False)
        with self.assertRaises(PermissionError):self.report()
        self.a.revoke_identity(self.t(OPERATOR),ANALYST)
        with self.assertRaises(PermissionError):self.run_review()

    def test_wrong_key_expired_identity(self):
        wrong=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        for token in (self.lab.token(OWNER,key=wrong),self.lab.token(OWNER,offset=-121),self.t("synthetic-unknown")):
            with self.assertRaises(PermissionError):self.a.structure(token,TENANT)

    def test_independent_review_and_approver_minimal_view(self):
        self.active()
        self.run_review()
        self.assertEqual(self.report(APPROVER)["runs"],[])
        alert=self.report()["alerts"][0][0]
        with self.assertRaises(PermissionError):self.a.record_action(self.t(VIEWER),TENANT,SERVICE,alert,"x","ref")
        self.a.assign(self.t(OWNER),TENANT,SERVICE,ANALYST,"reviewer")
        self.a.record_action(self.t(ANALYST),TENANT,SERVICE,alert,"x","ref")
        with self.assertRaises(PermissionError):self.a.verify_action(self.t(ANALYST),TENANT,SERVICE,alert,5,2,"ref")
        self.assertEqual(self.report()["pending"],1)

    def test_sliding_window_and_pilot_expiry(self):
        self.active()
        self.run_review()
        self.now+=timedelta(hours=25)
        with self.assertRaises(ValueError):self.run_review()
        self.now+=timedelta(days=15)
        with self.assertRaises(PermissionError):self.ingest()
        self.a.start_pilot(self.t(OWNER),TENANT,SERVICE,"pilot-2",14)
        self.assertEqual([x[3] for x in self.report()["pilots"]],["closed","active"])

    def test_semantic_uses_exact_batch_and_failure_rolls_back(self):
        self.active()
        calls=[]
        def encoder(texts):
            calls.append(texts)
            return [[1]+[0]*1023 for _ in texts]
        self.a=self.lab.reopen(encoder)
        r=self.run_review()
        self.assertEqual(calls,[["طلبي ما وصل"]*5])
        self.assertEqual(r["semantic"]["count"],10)
        self.assertEqual(r["semantic"]["status"],"encoder_diagnostic_only")
        self.ingest(records(("الجديد",),8))
        self.a=self.lab.reopen(lambda texts:[[1] for _ in texts])
        with self.assertRaises(ValueError):self.run_review()
        self.assertEqual(len(self.report()["runs"]),1)

    def test_duplicate_organization_and_bad_hierarchy(self):
        with self.assertRaises(sqlite3.IntegrityError):self.a.create_org(self.t(OPERATOR),TENANT,"other",OWNER)
        with self.assertRaises(PermissionError):self.a.add_department(self.t(OWNER),TENANT,"not-a-branch","d","d")
        with self.assertRaises(ValueError):self.a.create_org(self.t(OPERATOR),"real-customer","Real",OWNER)

if __name__=="__main__":unittest.main()
