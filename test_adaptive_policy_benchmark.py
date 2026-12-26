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
