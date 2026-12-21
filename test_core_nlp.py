import unittest
from quality_lab.core_nlp import analyze

class NLPTests(unittest.TestCase):
    def test_negation(self):
        self.assertEqual(analyze('ماني راضي')['sentiment'],'negative')
    def test_dialect(self):
        self.assertEqual(analyze('سحبوا علي')['sentiment'],'negative')
    def test_positive_negation(self):
        self.assertEqual(analyze('ما قصر')['sentiment'],'positive')
    def test_mixed_review(self):
        self.assertEqual(analyze('زين بس ما وصل')['status'],'review_mixed')
    def test_unknown(self):
        self.assertEqual(analyze('الطلب اليوم')['status'],'abstain')
    def test_empty(self):
        self.assertEqual(analyze('')['status'],'abstain')
