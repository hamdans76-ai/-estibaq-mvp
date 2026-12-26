import unittest
from quality_lab.adaptive_confirmation import replay_adaptive_confirmation

class AdaptiveConfirmationTests(unittest.TestCase):
    def test_sparse_dense_and_urgent(self):
        rows=[("small",0,10,10,100,1,100,2,False),
              ("dense",0,10,10,10000,100,10000,200,False),
              ("dense",10,20,20,10000,100,10000,200,False),
              ("urgent",10,20,20,None,0,None,1,True)]
        r=replay_adaptive_confirmation(rows,alpha=.05,min_rate_delta=5,max_gap=10)
        self.assertEqual([s["state"] for s in r["states"]],
                         ["radar","watch","alert_review","urgent_review"])
        self.assertFalse(r["release_authorized"])

    def test_missing_exposure_no_escalation(self):
        r=replay_adaptive_confirmation([("a",0,10,10,None,1,100,5,False)],
                                       alpha=.05,min_rate_delta=5,max_gap=10)
        self.assertEqual(r["states"][0]["state"],"radar")
        self.assertIsNone(r["evidence"][0]["evidence"]["increase_p"])
