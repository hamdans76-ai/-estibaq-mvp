import unittest
from quality_lab.competitive_lead_time import compare

class TestPairedLeadTimeComparison(unittest.TestCase):
    def test_common_events_and_deltas(self):
        r = compare(iter([("a", 50), ("b", 70)]),
                    [("a", 40), ("b", 60)], [("a", 45), ("x", 20)],
                    0, 100, 20)
        self.assertEqual(r["recall_delta"], .5)
        self.assertEqual(r["precision_delta"], .5)
        self.assertEqual(r["false_event_alert_delta"], -1)
        self.assertEqual(r["median_lead_delta_seconds"], 5)
        self.assertFalse(r["lead_delta_is_paired"])
        self.assertFalse(r["superiority_established"])
        self.assertFalse(r["release_authorized"])

    def test_missing_denominators(self):
        r = compare([], [], [], 0, 100, 20)
        for key in ("recall_delta", "precision_delta", "median_lead_delta_seconds"):
            self.assertIsNone(r[key])

    def test_invalid_truth(self):
        with self.assertRaises(ValueError):
            compare([("a", 50), ("a", 60)], [], [], 0, 100, 20)

if __name__ == "__main__":
    unittest.main()
