import unittest
from quality_lab.adaptive_rate_evidence import rate_evidence

class AdaptiveRateEvidenceTests(unittest.TestCase):
    def test_sparse_and_dense_same_rates(self):
        small=rate_evidence(100,1,100,2)
        large=rate_evidence(10000,100,10000,200)
        self.assertAlmostEqual(small["increase_p"],0.5)
        self.assertLess(large["increase_p"],0.001)
        self.assertEqual(small["after_rate"],large["after_rate"])
        self.assertFalse(large["auto_alert"])

    def test_missing_and_zero_exposure(self):
        for n in (None,0):
            self.assertIsNone(rate_evidence(n,1,100,2)["increase_p"])

    def test_volume_growth(self):
        result=rate_evidence(100,1,1000,10)
        self.assertEqual(result["before_rate"],result["after_rate"])
        self.assertGreater(result["increase_p"],0.1)

    def test_invalid_and_empty(self):
        with self.assertRaises(ValueError):
            rate_evidence(100,-1,100,0)
        self.assertEqual(rate_evidence(100,0,100,0)["status"],"no_observed_records")
