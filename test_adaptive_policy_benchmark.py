import unittest
from quality_lab.adaptive_policy_benchmark import benchmark

class AdaptiveBenchmarkTests(unittest.TestCase):
    def test_tradeoff(self):
        r=benchmark()
        m=r["metrics"]
        self.assertEqual([m[k]["early_detected"] for k in ("count","rate","adaptive")],[2,2,2])
        self.assertEqual([m[k]["false_event_alerts"] for k in ("count","rate","adaptive")],[2,2,0])
        self.assertLess(m["adaptive"]["median_lead_seconds"],m["rate"]["median_lead_seconds"])
        self.assertFalse(r["superiority_established"])


    def test_failure_modes(self):
        from quality_lab.adaptive_policy_benchmark import failure_cases
        r=failure_cases()
        for key in ("sudden_noncritical","sparse_real_crisis","late_data"):
            self.assertEqual(r[key]["missed"],1)
        self.assertEqual(r["seasonal_reference_mismatch"]["false_event_alerts"],1)
        self.assertEqual(r["late_data"]["late_or_outside"],1)
