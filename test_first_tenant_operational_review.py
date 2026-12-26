import unittest
from quality_lab.first_tenant_gate import REQUIRED, operational_review

class OperationalReviewTests(unittest.TestCase):
    def test_all_claims_do_not_authorize_release(self):
        result=operational_review(dict.fromkeys(REQUIRED,True))
        self.assertTrue(result["checklist_complete"])
        self.assertFalse(result["evidence_verified"])
        self.assertFalse(result["pilot_authorized"])
        self.assertFalse(result["production_authorized"])

    def test_missing_security_and_language(self):
        result=operational_review({"security_audit":False,"independent_language_evaluation":False})
        self.assertIn("security_audit",result["groups"]["security"]["missing"])
        self.assertIn("independent_language_evaluation",result["groups"]["language"]["missing"])
        self.assertEqual(result["operational_status"],"review_required")

    def test_every_required_gate_grouped_once(self):
        result=operational_review({})
        missing=[k for group in result["groups"].values() for k in group["missing"]]
        self.assertCountEqual(missing,REQUIRED)
