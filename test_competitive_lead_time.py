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


from quality_lab.competitive_lead_time import replay_snapshots, compare

class ReplaySnapshotTests(unittest.TestCase):
    def test_synthetic_comparison(self):
        rows = [("a",30,35,150,4), ("a",40,45,200,10),
                ("b",45,50,150,4), ("x",20,20,2000,10),
                ("sparse",25,25,10,3)]
        r = replay_snapshots(rows,start=0,end=100)
        self.assertEqual(r["abstentions"],1)
        self.assertEqual(r["candidate"],[("a",35),("a",45),("b",50)])
        m = compare([("a",50),("b",65)],r["candidate"],r["baseline"],0,100,20)
        self.assertEqual(m["candidate"]["early_recall"],1)
        self.assertEqual(m["baseline"]["early_recall"],.5)
        self.assertEqual(m["candidate"]["median_lead_seconds"],15)
        self.assertEqual(m["baseline"]["median_lead_seconds"],5)
        self.assertFalse(m["superiority_established"])
    def test_invalid_availability(self):
        with self.assertRaises(ValueError):
            replay_snapshots([("a",30,20,100,3)],start=0,end=100)
    def test_duplicate_snapshot(self):
        with self.assertRaises(ValueError):
            replay_snapshots([("a",20,20,100,3),("a",20,21,100,3)],start=0,end=100)


from quality_lab.competitive_lead_time import replay_cases

class ReplayCasesTests(unittest.TestCase):
    def test_positive_and_negative_cases(self):
        r=replay_cases()
        self.assertEqual(len(r),7)
        self.assertEqual(r["gradual"]["metrics"]["median_lead_delta_seconds"],10)
        self.assertEqual(r["sudden"]["metrics"]["median_lead_delta_seconds"],0)
        self.assertEqual(r["volume_growth"]["metrics"]["candidate"]["false_event_alerts"],0)
        self.assertEqual(r["sparse"]["abstentions"],1)
        self.assertEqual(r["false_rate_signal"]["metrics"]["candidate"]["false_event_alerts"],1)
        self.assertEqual(r["late_availability"]["metrics"]["candidate"]["early_detected"],0)
        self.assertEqual(r["seasonal_proxy"]["metrics"]["baseline"]["false_event_alerts"],1)


from quality_lab.competitive_lead_time import confirm_signals

class ConfirmationPolicyTests(unittest.TestCase):
    def test_confirmation_and_urgent_review(self):
        rows = [("a",0,10,10,True,False),("b",0,10,10,True,False),
                ("a",10,20,20,True,False),("c",10,20,20,False,True)]
        self.assertEqual([r["state"] for r in confirm_signals(rows)],
                         ["watch","watch","alert_review","urgent_review"])

    def test_reset_and_gap(self):
        rows = [("a",0,10,10,True,False),("a",10,20,20,False,False),
                ("a",20,30,30,True,False),("a",50,60,60,True,False)]
        self.assertEqual([r["state"] for r in confirm_signals(rows,max_gap=5)],
                         ["watch","radar","watch","watch"])

    def test_overlap_rejected(self):
        with self.assertRaises(ValueError):
            confirm_signals([("a",0,10,10,True,False),("a",5,15,15,True,False)])
