import unittest
from streamlit.testing.v1 import AppTest
class QualityPreviewTests(unittest.TestCase):
    def test_coverage_gate(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any('مؤشر ESQI: غير متاح' in m.value for m in app.markdown))
        app.checkbox[0].check().run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any('مؤشر ESQI: 83.75' in m.value for m in app.markdown))

    def test_coverage_ledger_sector_views(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any('أيام التغطية المكتملة: 6/7' in m.value for m in app.markdown))
        self.assertTrue(any('سجلات الشكاوى لكل 1000 معاملة: غير متاح' in m.value for m in app.markdown))
        self.assertTrue(any('القطاع الحكومي: حجز المواعيد' in m.value for m in app.markdown))
        app.checkbox[0].check().run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any('أيام التغطية المكتملة: 7/7' in m.value for m in app.markdown))
        self.assertTrue(any('سجلات الشكاوى لكل 1000 معاملة: 8.0' in m.value for m in app.markdown))
