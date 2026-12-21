import unittest
from quality_lab.core_nlp import analyze

class ReviewSignalTests(unittest.TestCase):
    def test_sarcasm(self):
        for t in ['يا سلام انتظر ساعات','ما شاء الله ما وصل','يعطيكم العافية ننتظر ايام']:
            self.assertEqual(analyze(t),{'sentiment':None,'status':'review_sarcasm'})
    def test_implicit(self):
        for t in ['إلى متى الطلب','لين متى ننتظر','كم مرة اتصل','كل شوي يتغير','للحين ما وصل']:
            self.assertEqual(analyze(t),{'sentiment':None,'status':'review_implicit'})
    def test_praise_not_sarcasm(self):
        self.assertNotEqual(analyze('يعطيكم العافية على الخدمة')['status'],'review_sarcasm')
    def test_mixed_priority(self):
        self.assertEqual(analyze('زين بس للحين ما وصل')['status'],'review_mixed')
    def test_no_automatic_negative(self):
        self.assertIsNone(analyze('للحين الطلب')['sentiment'])
