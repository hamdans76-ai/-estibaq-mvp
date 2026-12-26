import unittest
from quality_lab.competitive_lead_time import evaluate

class LeadTimeTests(unittest.TestCase):
    def test_early_and_false(self):
        r=evaluate([("a",50),("b",60)],[("a",40),("a",45),("x",30)],0,100,20)
        self.assertEqual(r["median_lead_seconds"],10)
        self.assertEqual(r["early_precision"],0.5)
        self.assertEqual(r["early_recall"],0.5)
        self.assertFalse(r["release_authorized"])
    def test_censored(self):
        r=evaluate([("a",5)],[("a",2),("x",95)],0,100,20)
        self.assertEqual(r["censored_alerts"],2)
        self.assertIsNone(r["early_precision"])
    def test_late(self):
        r=evaluate([("a",50)],[("a",50)],0,100,20)
        self.assertEqual(r["late_or_outside"],1)
        self.assertEqual(r["early_recall"],0)
    def test_invalid(self):
        with self.assertRaises(ValueError):
            evaluate([("a",50),("a",60)],[],0,100,20)
    def test_empty(self):
        r=evaluate([],[],0,100,20)
        self.assertIsNone(r["early_recall"])
        self.assertIsNone(r["median_lead_seconds"])

# Include the comparison contract in root unittest discovery.
from quality_lab.test_lead_time_comparison_contract import TestPairedLeadTimeComparison
