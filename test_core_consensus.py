import unittest
from quality_lab.core_consensus import decide

class ConsensusTests(unittest.TestCase):
    def test_agreement(self):
        self.assertEqual(decide('وصل الطلب','positive','positive')['sentiment'],'positive')
    def test_disagreement(self):
        r=decide('وصل الطلب','negative','positive')
        self.assertEqual((r['sentiment'],r['priority']),(None,'high'))
    def test_rule_conflict(self):
        self.assertEqual(decide('ماني راضي','positive','positive')['status'],'review_disagreement')
    def test_mixed(self):
        self.assertEqual(decide('زين بس تأخر','negative','negative')['status'],'review_mixed')
    def test_missing(self):
        self.assertEqual(decide('وصل الطلب',None,'neutral')['status'],'review_missing_prediction')
    def test_invalid(self):
        self.assertEqual(decide('', 'positive','positive')['status'],'invalid_input')
