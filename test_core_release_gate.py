import copy
import json
import unittest
from datetime import timedelta
from pathlib import Path
from quality_lab.core_release_gate import (
    assess,capture_digest,_time,WORKFLOWS,MODEL_REVISION,SNAPSHOT,
)

# This file is a historical normalized connector capture, not a current release
# attestation. Positive variations in this test are fabricated fixtures only.
CAPTURE=Path("quality_lab/release_evidence/3ed84336.json")
PIN="adacd35cdb258a445608a625af00deafc0446b3cfdb741b8d65ed8e3fbdb6871"


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.data=json.loads(CAPTURE.read_text())
        self.candidate=self.data["candidate"]
        self.now=_time(self.data["captured_at"])

    def run_gate(self,**kw):
        args=dict(candidate=self.candidate,pinned_digest=capture_digest(self.data),as_of=self.now)
        args.update(kw)
        return assess(self.data,**args)

    def run_for(self,key):
        return next(r for r in self.data["runs"] if r["path"]==WORKFLOWS[key][0])

    def gate(self,name):
        return self.run_gate()["gates"][name]

    def test_actual_capture_only_three_technical_passes(self):
        r=self.run_gate(pinned_digest=PIN)
        self.assertEqual(r["gates"]["regression"]["test_executions"],723)
        passed={k for k,v in r["gates"].items() if v["status"]=="passed"}
        self.assertEqual(passed,{"regression","browser","static_analysis"})
        self.assertFalse(r["technical_evidence_complete"])
        self.assertFalse(r["release_authorized"])
        self.assertFalse(r["commercial_readiness_established"])

    def test_actual_capture_rls_does_not_require_python(self):
        data=json.loads(Path("quality_lab/release_evidence/90f94c38.json").read_text())
        result=assess(data,candidate=data["candidate"],
                      pinned_digest="cb5d27339030e860764c28913723b42fb2aff29df566dec72cd0e9c1ad6e5c87",
                      as_of=_time(data["captured_at"]))
        self.assertEqual(result["gates"]["regression"]["test_executions"],763)
        self.assertEqual({k for k,v in result["gates"].items() if v["status"]=="passed"},
                         {"regression","browser","static_analysis","rls"})
        self.assertFalse(result["technical_evidence_complete"])
        self.assertFalse(result["release_authorized"])

    def test_rls_container_setup_required(self):
        data=json.loads(Path("quality_lab/release_evidence/90f94c38.json").read_text())
        r=next(r for r in data["runs"] if r["path"]==WORKFLOWS["rls"][0])
        step=next(s for s in r["jobs"][0]["steps"] if s["name"]=="Initialize containers")
        step["conclusion"]="skipped"
        result=assess(data,candidate=data["candidate"],pinned_digest=capture_digest(data),
                      as_of=_time(data["captured_at"]))
        self.assertEqual(result["gates"]["rls"]["reason"],"required_setup_step_not_successful")

    def test_digest_tampering(self):
        self.data["holdout"]={"n":200}
        with self.assertRaises(ValueError):
            self.run_gate(pinned_digest=PIN)

    def test_different_candidate_cannot_use_historical_capture(self):
        with self.assertRaises(ValueError):
            self.run_gate(candidate="a"*40)

    def test_stale_future_capture(self):
        with self.assertRaises(ValueError):
            self.run_gate(as_of=self.now+timedelta(hours=25))
        with self.assertRaises(ValueError):
            self.run_gate(as_of=self.now-timedelta(seconds=1))

    def test_missing_and_duplicate_workflows(self):
        r=self.run_for("regression")
        self.data["runs"].remove(r)
        self.assertEqual(self.gate("regression")["status"],"blocked")
        duplicate=copy.deepcopy(self.run_for("browser"))
        duplicate["id"]+=1;duplicate["jobs"][0]["id"]+=1
        self.data["runs"].append(duplicate)
        self.assertEqual(self.gate("browser")["reason"],"missing_or_ambiguous_workflow")

    def test_duplicate_job_or_run_identity_rejected(self):
        self.data["runs"].append(copy.deepcopy(self.run_for("regression")))
        with self.assertRaises(ValueError):
            self.run_gate()

    def test_mismatch_exact_commit_repo_branch_event(self):
        for key,bad in (("head_sha","a"*40),("repository","another/repo"),
                        ("head_repository","fork/repo"),("head_branch","main"),
                        ("event","pull_request")):
            r=self.run_for("regression")
            before=r[key];r[key]=bad
            self.assertEqual(self.gate("regression")["reason"],"workflow_identity_mismatch")
            r[key]=before

    def test_running_or_cancelled_workflow_rejected(self):
        r=self.run_for("browser")
        r["status"]="in_progress"
        self.assertEqual(self.gate("browser")["status"],"blocked")
        r["status"]="completed";r["conclusion"]="cancelled"
        self.assertEqual(self.gate("browser")["status"],"blocked")

    def test_job_attempt_and_sha_binding(self):
        j=self.run_for("regression")["jobs"][0]
        for key,bad in (("run_attempt",2),("head_sha","a"*40),("run_id",123)):
            old=j[key];j[key]=bad
            self.assertEqual(self.gate("regression")["status"],"blocked")
            j[key]=old

    def test_missing_or_multiple_jobs_rejected(self):
        r=self.run_for("regression");j=r["jobs"][0]
        r["jobs"]=[]
        self.assertEqual(self.gate("regression")["status"],"blocked")
        j2=copy.deepcopy(j);j2["id"]+=1000
        r["jobs"]=[j,j2];r["total_jobs"]=2
        self.assertEqual(self.gate("regression")["status"],"blocked")

    def test_step_missing_skipped_or_duplicate(self):
        j=self.run_for("regression")["jobs"][0]
        s=next(s for s in j["steps"] if s["name"]=="Run python -m unittest discover -v")
        j["steps"].remove(s)
        self.assertEqual(self.gate("regression")["reason"],"required_step_missing")
        j["steps"].append(s);s["conclusion"]="skipped"
        self.assertEqual(self.gate("regression")["status"],"blocked")
        s["conclusion"]="success";j["steps"].append(copy.deepcopy(s))
        self.assertEqual(self.gate("regression")["reason"],"invalid_or_ambiguous_step")

    def test_skipped_install_blocks_security_even_static_pass(self):
        j=self.run_for("security")["jobs"][0]
        next(s for s in j["steps"] if s["name"].startswith("Run pip install pip-audit"))["conclusion"]="skipped"
        self.assertEqual(self.gate("static_analysis")["status"],"blocked")
        self.assertEqual(self.gate("dependency_audit")["status"],"blocked")

    def test_zero_test_count_or_missing_ok_blocks(self):
        j=self.run_for("regression")["jobs"][0]
        j["log_summary"]["test_executions"]=0
        self.assertEqual(self.gate("regression")["status"],"blocked")
        j["log_summary"]["test_executions"]=723;j["log_summary"]["unittest_ok"]=False
        self.assertEqual(self.gate("regression")["status"],"blocked")

    def test_missing_mobile_marker_blocks(self):
        self.run_for("browser")["jobs"][0]["log_summary"]["stage_h_viewports"]=["1280x800"]
        self.assertEqual(self.gate("browser")["status"],"blocked")

    def test_dependency_failure_not_overridden_by_zero_claim(self):
        self.run_for("security")["jobs"][0]["log_summary"]["dependency_findings"]=0
        self.assertEqual(self.gate("dependency_audit")["status"],"blocked")
        self.assertEqual(self.gate("static_analysis")["status"],"passed")

    def test_static_claim_cannot_override_step_failure(self):
        r=self.run_for("security")
        next(s for s in r["jobs"][0]["steps"] if s["name"]=="Static code audit")["conclusion"]="failure"
        self.assertEqual(self.gate("static_analysis")["status"],"blocked")

    def test_stale_job_timestamp(self):
        r=self.run_for("browser");r["updated_at"]="2026-12-20T11:00:00Z"
        self.assertEqual(self.gate("browser")["status"],"blocked")

    def test_future_job_timestamp(self):
        r=self.run_for("browser");r["updated_at"]=(self.now+timedelta(hours=1)).isoformat()
        self.assertEqual(self.gate("browser")["status"],"blocked")

    def test_invalid_holdout_is_blocked(self):
        for h in ({"n":2,"procedure_pilot":True}, {"n":200,"kind":"general_sts"}):
            self.data["holdout"]=h
            self.assertEqual(self.gate("independent_holdout")["reason"],"unqualified_or_mismatched_holdout_metadata")

    def test_structurally_complete_holdout_cannot_certify_people(self):
        self.data["holdout"]={"candidate":self.candidate,"kind":"independent_saudi_complaint_holdout",
            "n":200,"procedure_pilot":False,"pilot_size_met":True,"model_revision":MODEL_REVISION,
            "model_snapshot_sha256":SNAPSHOT,"model_weights_verified":True,"embedding_dimensions":1024,
            "manifest_sha256":"a"*64,"gold_sha256":"b"*64,"aggregate_sha256":"c"*64,
            "provenance_attestation_sha256":"d"*64,
            "label_counts":{"same_issue":100,"different_issue":100,"uncertain":0}}
        self.assertEqual(self.gate("independent_holdout")["reason"],
                         "external_independent_provenance_and_acceptance_not_verified")
        self.data["holdout"]["label_counts"]["different_issue"]=0
        self.assertEqual(self.gate("independent_holdout")["reason"],"unqualified_or_mismatched_holdout_metadata")

    def test_fabricated_clean_technical_evidence_still_no_release(self):
        # Synthetic positive structure to test policy, not new measured evidence.
        r=self.run_for("security");r["conclusion"]="success";j=r["jobs"][0];j["conclusion"]="success"
        next(s for s in j["steps"] if s["name"]=="Dependency vulnerability audit")["conclusion"]="success"
        j["log_summary"]["dependency_findings"]=0
        path,name,job,required=WORKFLOWS["rls"]
        r=copy.deepcopy(self.run_for("regression"))
        r.update(id=900001,path=path,name=name)
        j=r["jobs"][0];j.update(id=900002,name=job,run_id=r["id"],
                               log_summary={"rls_lab_pass":True})
        j["steps"]=[{"name":n,"status":"completed","conclusion":"success"}
                    for n in ("Initialize containers","Run actions/checkout@v4",*required)]
        self.data["runs"].append(r)
        result=self.run_gate()
        self.assertTrue(result["technical_evidence_complete"])
        self.assertFalse(result["release_authorized"])
        self.assertEqual(result["status"],"not_release_ready")
        self.assertEqual(result["gates"]["field_pilot"]["status"],"blocked")


if __name__=="__main__":
    unittest.main()
