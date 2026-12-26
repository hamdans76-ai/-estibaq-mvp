import unittest
from datetime import date,timedelta
from quality_lab.core_coverage_demo import scenario,volume_scenario
from quality_lab.connect_impact import assess

class ImpactTests(unittest.TestCase):
    def check(self,a,b):
        return assess(a,b,tenant="demo",roles={"analyst"},intervention_day=a["snapshot"].end)
    def test_improvement(self):
        a,b,_=scenario(date(2026,12,22),complete=True)
        r=self.check(a,b)
        self.assertEqual(r["status"],"observed_improvement")
        self.assertFalse(r["closure_authorized"])
        self.assertFalse(r["causality_established"])
    def test_volume(self):
        a,b=volume_scenario(date(2026,12,22),complete=True)
        r=self.check(a,b)
        self.assertEqual(r["status"],"observed_improvement")
        self.assertTrue(r["comparison"]["direction_conflict"])
    def test_missing(self):
        a,b,_=scenario(date(2026,12,22),complete=False)
        self.assertEqual(self.check(a,b)["status"],"insufficient_exposure")
    def test_boundary(self):
        a,b,_=scenario(date(2026,12,22),complete=True)
        with self.assertRaises(ValueError):
            assess(a,b,tenant="demo",roles={"analyst"},intervention_day=a["snapshot"].end+timedelta(days=1))
