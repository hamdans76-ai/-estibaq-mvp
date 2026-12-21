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
