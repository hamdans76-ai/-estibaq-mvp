import unittest
from streamlit.testing.v1 import AppTest

class ComplaintPreviewTests(unittest.TestCase):
    def test_review_table(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertFalse(app.exception)
        tables=[t.value for t in app.table]
        review=next(t for t in tables if 'حالة التحليل' in t.columns)
        self.assertEqual(len(review),5)
        self.assertIn('مراجعة عاجلة',review['الأولوية'].tolist())
        self.assertIn('مشاعر مختلطة',review['حالة التحليل'].tolist())
        self.assertIn('شكوى ضمنية',review['حالة التحليل'].tolist())
