import unittest
from itertools import product
from quality_lab.core_consensus import decide

class ConsensusMatrixTests(unittest.TestCase):
    def test_all_prediction_pairs(self):
        labels=('negative','neutral','positive',None,'invalid')
        for a,b in product(labels,repeat=2):
            with self.subTest(a=a,b=b):
                r=decide('الطلب اليوم',a,b)
                expected=a if a==b and a in labels[:3] else None
                self.assertEqual(r['sentiment'],expected)
                self.assertEqual(r['priority'],'high' if 'negative' in (a,b) else 'normal')
    def test_rule_negative_preserved(self):
        for a,b in product(('positive','neutral',None),repeat=2):
            r=decide('ماني راضي',a,b)
            self.assertIsNone(r['sentiment'])
            self.assertEqual(r['priority'],'high')
