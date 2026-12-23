import json
import unittest
from pathlib import Path
from quality_lab.core_release_gate import assess,capture_digest,_time,SCHEMA,SCHEMA_V2
from quality_lab.core_urgency_protocol import POLICY,LEGACY_MAIN,DOMAINS,_metrics

CAPTURE=Path("quality_lab/release_evidence/cdba2d75.json")
PIN="fbcaae1e785c624004bf0abeb5271ed547ef8a7eb121ce6dfff00aaf9110e0da"


def hypothetical(candidate,*,floor=True):
    # Fabricated aggregate exclusively for exercising validator structure.
    # Never a capture, independently authored sample or quality measurement.
    labels={"urgent_review":80,"routine_review":80,"uncertain":40}
    def arm(tp,fp):
        return _metrics([("urgent_review",True)]*tp+[("urgent_review",False)]*(80-tp)
                        +[("routine_review",True)]*fp+[("routine_review",False)]*(80-fp)
                        +[("uncertain",False)]*40)
    report=dict(policy=POLICY,status="diagnostic_floor_met_external_verification_required"
                if floor else "diagnostic_floor_not_met",cases=200,gold_labels=labels,
                label_counts_by_domain={d:{k:v//4 for k,v in labels.items()} for d in DOMAINS},
                reviewer_exact_agreement=.9,composition_met=True,legacy_missing=0,
                legacy_warnings_suppressed=0,arms={"legacy":arm(70,5),"text":arm(75,9),
                    "parallel":arm(80 if floor else 76,10)},
                diagnostic_floor_met=floor,independent_identity_verified=False,
                production_switch_authorized=False,semantic_pair_credit=0)
    return dict(candidate=candidate,legacy_sha=LEGACY_MAIN,kind="independent_individual_urgency_holdout",
                evidence_kind="human_submission_unverified",origin="external_capture_unverified",
                manifest_sha256="a"*64,gold_sha256="b"*64,prediction_sha256="c"*64,
                aggregate_sha256=capture_digest(report),provenance_attestation_sha256="d"*64,
                aggregate=report)


class UrgencyReleaseGateTests(unittest.TestCase):
    def setUp(self):
        self.data=json.loads(CAPTURE.read_text(encoding="utf-8"))
        self.candidate=self.data["candidate"]
        self.now=_time(self.data["captured_at"])

    def assess(self,pin=None):
        return assess(self.data,candidate=self.candidate,pinned_digest=pin or capture_digest(self.data),
                      as_of=self.now)

    def claim(self,**kw):
        c=hypothetical(self.candidate,**kw)
        self.data["urgency"]=c
        return c

    def gate(self):
        return self.assess()["gates"]["independent_urgency"]

    def repin_claim(self,c):
        c["aggregate_sha256"]=capture_digest(c["aggregate"])

    def test_real_connector_capture_four_passed_and_separate_blockers(self):
        result=self.assess(PIN)
        self.assertEqual(result["gates"]["regression"]["test_executions"],876)
        self.assertEqual({k for k,v in result["gates"].items() if v["status"]=="passed"},
                         {"regression","browser","rls","static_analysis"})
        for k in ("dependency_audit","independent_holdout","independent_urgency","engine_contract_parity"):
            self.assertEqual(result["gates"][k]["status"],"blocked")
        self.assertFalse(result["release_authorized"])

    def test_v2_required_explicit_urgency_and_v1_compatible(self):
        del self.data["urgency"]
        with self.assertRaises(ValueError):
            self.assess()
        self.data["schema"]=SCHEMA
        self.assertEqual(self.gate()["reason"],"no_independent_urgency_evidence")
        self.data["urgency"]=None
        with self.assertRaises(ValueError):
            self.assess()

    def test_structural_floor_never_authorizes_replacement(self):
        self.claim()
        self.assertEqual(self.gate()["reason"],"external_urgency_provenance_capture_and_acceptance_not_verified")
        self.assertFalse(self.assess()["release_authorized"])
        self.assertEqual(self.assess()["gates"]["engine_contract_parity"]["status"],"blocked")

    def test_fixture_and_mock_capture_never_qualify(self):
        for k in ("evidence_kind","origin"):
            c=self.claim();c[k]="fixture_only"
            self.assertEqual(self.gate()["reason"],"urgency_fixture_or_wrong_capture_kind")

    def test_exact_candidate_and_distinct_digests(self):
        for k,v in (("candidate","e"*40),("legacy_sha","f"*40),("prediction_sha256","a"*64)):
            c=self.claim();c[k]=v
            self.assertEqual(self.gate()["reason"],"unqualified_or_mismatched_urgency_metadata")

    def test_urgency_cannot_reuse_semantic_artifact(self):
        c=self.claim()
        self.data["holdout"]={"manifest_sha256":c["manifest_sha256"]}
        self.assertEqual(self.gate()["reason"],"semantic_and_urgency_artifacts_reused")

    def test_subthreshold_even_with_95_percent_point_estimate(self):
        self.claim(floor=False)
        self.assertEqual(self.gate()["reason"],"urgency_diagnostic_threshold_not_met")

    def test_reject_changed_metrics_or_unpinned_aggregate(self):
        c=self.claim();c["aggregate"]["arms"]["parallel"]["recall"]=.5
        self.assertEqual(self.gate()["reason"],"unqualified_or_mismatched_urgency_metadata")
        self.repin_claim(c)
        self.assertEqual(self.gate()["reason"],"unqualified_or_mismatched_urgency_metadata")

    def test_reject_inconsistent_counts_and_self_approval(self):
        edits=(("legacy_missing",4),("semantic_pair_credit",200),("independent_identity_verified",True),
               ("production_switch_authorized",True),("reviewer_exact_agreement",.999))
        for k,value in edits:
            c=self.claim();c["aggregate"][k]=value;self.repin_claim(c)
            self.assertEqual(self.gate()["reason"],"unqualified_or_mismatched_urgency_metadata",k)

    def test_reject_domain_skew_claim_or_privacy_fields(self):
        c=self.claim();c["aggregate"]["label_counts_by_domain"]["government"]["urgent_review"]-=1
        self.repin_claim(c)
        self.assertEqual(self.gate()["reason"],"unqualified_or_mismatched_urgency_metadata")
        c=self.claim();c["aggregate"]["private_text"]="fixture"
        self.repin_claim(c)
        self.assertEqual(self.gate()["reason"],"unqualified_or_mismatched_urgency_metadata")


if __name__=="__main__":
    unittest.main()
