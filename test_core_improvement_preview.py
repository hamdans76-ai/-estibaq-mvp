import unittest
from streamlit.testing.v1 import AppTest
class ImprovementPreviewTests(unittest.TestCase):
    def test_improvement(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any('أثر التحسين: غير متاح' in m.value for m in app.markdown))
        app.checkbox[0].check().run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any('أثر التحسين: 10.0 نقطة مئوية' in m.value for m in app.markdown))
