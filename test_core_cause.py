import unittest
from quality_lab.core_cause import classify

class CauseTests(unittest.TestCase):
    def test_delivery(self):
        self.assertEqual(classify('التوصيل تأخر')['categories'],[{'category':'delivery','evidence':'التوصيل'}])
    def test_multiple(self):
        self.assertEqual({x['category'] for x in classify('انخصم المبلغ و التطبيق ما يشتغل')['categories']},{'payment','technical'})
    def test_no_causal_claim(self):
        self.assertIsNone(classify('الدعم ممتاز')['root_cause'])
    def test_unknown(self):
        self.assertEqual(classify('ما ادري')['status'],'abstain')
    def test_invalid(self):
        self.assertEqual(classify(None)['categories'],[])
