import unittest
from quality_lab.core_learning import evaluate_candidate

class LearningTests(unittest.TestCase):
    def setUp(self):
        self.base = dict(macro_f1=.7, negative_recall=.9)
        self.kw = dict(holdout_id='synthetic-v1', reviewed=True, leakage_free=True)
    def test_improvement(self):
        self.assertEqual(evaluate_candidate(self.base,dict(self.base,macro_f1=.8),**self.kw),'pending_human_review')
    def test_regression(self):
        self.assertEqual(evaluate_candidate(self.base,dict(macro_f1=.8,negative_recall=.8),**self.kw),'rejected')
    def test_equal(self):
        self.assertEqual(evaluate_candidate(self.base,self.base,**self.kw),'no_improvement')
    def test_leakage(self):
        self.assertEqual(evaluate_candidate(self.base,self.base,**dict(self.kw,leakage_free=False)),'blocked')
    def test_invalid(self):
        self.assertEqual(evaluate_candidate(self.base,dict(self.base,macro_f1=float('nan')),**self.kw),'blocked')
    def test_unreviewed(self):
        self.assertEqual(evaluate_candidate(self.base,self.base,**dict(self.kw,reviewed=False)),'blocked')
