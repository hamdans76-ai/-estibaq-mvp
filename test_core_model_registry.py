import unittest
from quality_lab.core_model_registry import Registry, propose, approve, rollback
class RegistryTests(unittest.TestCase):
    def candidate(self, recall=.95):
        return propose(Registry('v1'),'v2',dict(macro_f1=.7,negative_recall=.9),dict(macro_f1=.8,negative_recall=recall),holdout_id='test',reviewed=True,leakage_free=True)
    def test_no_automatic_promotion(self):
        self.assertEqual(self.candidate().active,'v1')
    def test_approve_rollback(self):
        r=approve(self.candidate(),'v2','reviewer',{'model_reviewer'})
        self.assertEqual((r.active,r.previous),('v2','v1'))
        r=rollback(r,'reviewer',{'model_reviewer'})
        self.assertEqual(r.active,'v1')
        self.assertEqual(len(r.audit),3)
    def test_rejected(self):
        with self.assertRaises(ValueError):
            approve(self.candidate(.8),'v2','reviewer',{'model_reviewer'})
    def test_unauthorized(self):
        with self.assertRaises(PermissionError):
            approve(self.candidate(),'v2','viewer',{'analyst'})
    def test_wrong_version(self):
        with self.assertRaises(ValueError):
            approve(self.candidate(),'v3','reviewer',{'model_reviewer'})
