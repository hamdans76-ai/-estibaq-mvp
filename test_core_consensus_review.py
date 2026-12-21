import unittest
from quality_lab.core_consensus import decide

class ConsensusReviewTests(unittest.TestCase):
    def test_review_signals_override_agreement(self):
        for text,status in [('يا سلام انتظر ساعات','review_sarcasm'),('لين متى ننتظر','review_implicit'),('زين بس ما وصل','review_mixed')]:
            for label in ('positive','neutral','negative'):
                with self.subTest(text=text,label=label):
                    result=decide(text,label,label)
                    self.assertIsNone(result['sentiment'])
                    self.assertEqual(result['status'],status)
                    if label=='negative':
                        self.assertEqual(result['priority'],'high')
