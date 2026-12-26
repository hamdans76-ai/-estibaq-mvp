import unittest
from quality_lab.first_tenant_gate import assess,REQUIRED
from quality_lab.first_tenant_journey import review_journey
from quality_lab.connect_org_profile import profile

class FirstTenantTests(unittest.TestCase):
    def test_checklist(self):
        self.assertFalse(assess({})["checklist_complete"])
        result=assess(dict.fromkeys(REQUIRED,True))
        self.assertTrue(result["checklist_complete"])
        self.assertFalse(result["pilot_authorized"])
    def test_journey(self):
        p=profile("منشأة","SA","food",2,tenant="demo",roles={"owner"})
        r=dict(tenant="demo",branches={"b":{"name":"فرع"}},accounts={"a":{}})
        result=review_journey(p,r,dict(total=1,connected=1,fresh=1),tenant="demo",roles={"analyst"})
        self.assertIn("branch_count_mismatch",result["issues"])
        self.assertIn("identity_unverified",result["issues"])
        self.assertEqual(result["recommendation_mode"],"withheld")
        self.assertFalse(result["decision_authorized"])
