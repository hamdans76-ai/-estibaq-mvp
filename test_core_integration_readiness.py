"""Stage 9 v4: check actual archived CI evidence, adversarial fixture mutations only."""
import copy
from datetime import timedelta
import json
from pathlib import Path
import unittest

from quality_lab.core_release_gate import (
    assess,capture_digest,_time,WORKFLOWS,LOCAL_INTEGRATION_TESTS,SCHEMA_V3,SCHEMA_V4,
)

CAPTURE=Path("quality_lab/release_evidence/7ebdd33b.json")
PIN="3270a0acda671bad03e459979a922e42c1a6fe5d2685121033896a1734527e52"


class LocalIntegrationEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.data=json.loads(CAPTURE.read_text())
        self.now=_time(self.data["captured_at"])
        self.candidate=self.data["candidate"]

    def run_for(self,key):
        return next(r for r in self.data["runs"] if r["path"]==WORKFLOWS[key][0])

    def regression(self):
        return self.run_for("regression")["jobs"][0]["log_summary"]

    def check(self,**kwargs):
        args=dict(candidate=self.candidate,pinned_digest=capture_digest(self.data),as_of=self.now)
        args.update(kwargs)
        return assess(self.data,**args)

    def gate(self,name):
        return self.check()["gates"][name]

    def test_actual_capture_exact_named_suite_and_learning_fixture(self):
        report=self.check(pinned_digest=PIN)
        gates=report["gates"]
        self.assertEqual(self.data["schema"],SCHEMA_V4)
        self.assertEqual(gates["regression"]["test_executions"],971)
        self.assertEqual(gates["local_integration_switch"]["required_test_count"],45)
        self.assertEqual(gates["local_integration_switch"]["named_test_executions"],45)
        self.assertEqual({r["id"] for r in self.regression()["local_integration_tests"]},
                         LOCAL_INTEGRATION_TESTS)
        self.assertTrue(report["local_lab_evidence_complete"])
        self.assertEqual(gates["local_learning_fixture"]["train_rows"],3)
        self.assertEqual(gates["local_learning_fixture"]["holdout_rows"],3)
        self.assertTrue(gates["local_learning_fixture"]["fixture_only"])
        self.assertTrue(gates["local_learning_fixture"]["active_unchanged"])
        self.assertFalse(report["technical_evidence_complete"])
        self.assertEqual(gates["dependency_audit"]["audited_packages"],76)
        self.assertEqual(gates["dependency_audit"]["dependency_findings"],1)
        for k in ("independent_holdout","independent_urgency","engine_contract_parity",
                  "institutional_authentication","operational_recovery","release_decision"):
            self.assertEqual(gates[k]["status"],"blocked")
        self.assertFalse(report["release_authorized"])

    def test_count_alone_never_proves_named_switch(self):
        self.regression().pop("local_integration_tests")
        self.assertEqual(self.gate("regression")["status"],"passed")
        self.assertEqual(self.gate("local_integration_switch")["status"],"blocked")

    def test_missing_required_test_despite_equal_count_rejected(self):
        row=self.regression()["local_integration_tests"][0]
        row["id"]=row["id"].rsplit(".",1)[0]+".test_unrelated"
        self.assertEqual(self.gate("local_integration_switch")["status"],"blocked")

    def test_duplicate_test_id_rejected_even_if_all_required_present(self):
        self.regression()["local_integration_tests"].append(
            copy.deepcopy(self.regression()["local_integration_tests"][0]))
        self.assertEqual(self.gate("local_integration_switch")["status"],"blocked")

    def test_failed_skipped_and_spoofed_tests_block_gate(self):
        log=self.regression()
        baseline=copy.deepcopy(log["local_integration_tests"])
        for status in ("skipped","FAIL","error",True):
            log["local_integration_tests"]=copy.deepcopy(baseline)
            log["local_integration_tests"][0]["status"]=status
            self.assertEqual(self.gate("local_integration_switch")["status"],"blocked")
        log["local_integration_tests"]=copy.deepcopy(baseline)
        log["local_integration_tests"].append({"id":"fake_module.FakeTests.test_ok","status":"ok"})
        self.assertEqual(self.gate("local_integration_switch")["status"],"blocked")

    def test_missing_digest_or_invalid_total_blocks_local_gates(self):
        log=self.regression()
        old=log["regression_log_sha256"]
        log["regression_log_sha256"]="unknown"
        self.assertEqual(self.gate("local_integration_switch")["status"],"blocked")
        self.assertEqual(self.gate("local_learning_fixture")["status"],"blocked")
        log["regression_log_sha256"]=old
        log["test_executions"]=44
        self.assertEqual(self.gate("local_integration_switch")["status"],"blocked")

    def test_mismatched_candidate_stale_and_tampered_capture_rejected(self):
        for kw in ({"candidate":"a"*40},{"as_of":self.now+timedelta(hours=25)}):
            with self.assertRaises(ValueError):
                self.check(**kw)
        self.regression()["fixture_learning"]["train_rows"]=99
        with self.assertRaises(ValueError):
            self.check(pinned_digest=PIN)

    def test_wrong_job_or_failed_regression_never_certifies_named_tests(self):
        self.run_for("regression")["jobs"][0]["head_sha"]="b"*40
        self.assertEqual(self.gate("local_integration_switch")["status"],"blocked")
        self.assertEqual(self.gate("local_learning_fixture")["status"],"blocked")

    def test_historical_schema_cannot_claim_local_integration_evidence(self):
        self.data["schema"]=SCHEMA_V3
        report=self.check()
        self.assertFalse(report["local_lab_evidence_complete"])
        for k in ("local_integration_switch","local_learning_fixture"):
            self.assertEqual(report["gates"][k]["status"],"blocked")

    def test_learning_needs_unchanged_active_model_and_pending_human_review(self):
        log=self.regression()
        old=copy.deepcopy(log["fixture_learning"])
        for key,val in (("active_unchanged",False),("status","approved"),
                        ("holdout_rows",0),("train_rows",True),("candidate",{"macro_f1":1.5,"negative_recall":1})):
            log["fixture_learning"]=copy.deepcopy(old)
            log["fixture_learning"][key]=val
            self.assertEqual(self.gate("local_learning_fixture")["status"],"blocked")
        log.pop("fixture_learning")
        self.assertEqual(self.gate("local_learning_fixture")["status"],"blocked")

    def test_fabricated_clean_audit_does_not_approve_actual_models_or_release(self):
        # This is an intentional hypothetical mutation, not new security evidence.
        r=self.run_for("security")
        r["conclusion"]="success"
        j=r["jobs"][0]
        j["conclusion"]="success"
        step=next(s for s in j["steps"] if s["name"]=="Dependency vulnerability audit")
        step["conclusion"]="success"
        log=j["log_summary"]
        log["dependency_findings"]=0
        log["dependency_vulnerability_ids"]=[]
        log["audit_coverage"]["vulnerable_rows"]=0
        report=self.check()
        self.assertTrue(report["technical_evidence_complete"])
        self.assertTrue(report["local_lab_evidence_complete"])
        self.assertFalse(report["release_authorized"])
        self.assertFalse(report["commercial_readiness_established"])
        self.assertEqual(report["gates"]["engine_contract_parity"]["status"],"blocked")
        self.assertEqual(report["gates"]["independent_holdout"]["status"],"blocked")


if __name__=="__main__":
    unittest.main()
