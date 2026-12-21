import unittest
from quality_lab.core_severity import assess_text

class SeverityTests(unittest.TestCase):
    def test_safety(self):
        self.assertEqual(assess_text('صار حريق')['priority'],'urgent_review')
    def test_financial(self):
        self.assertEqual(assess_text('انخصم مرتين')['signals'][0]['kind'],'financial')
    def test_blocked(self):
        self.assertEqual(assess_text('ما أقدر أدخل')['priority'],'review')
    def test_no_verified_severity(self):
        self.assertIsNone(assess_text('حريق')['verified_severity'])
    def test_unknown(self):
        self.assertEqual(assess_text('الطلب اليوم')['priority'],'unknown')
