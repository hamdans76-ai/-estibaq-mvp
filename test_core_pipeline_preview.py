import unittest
from streamlit.testing.v1 import AppTest

class PipelinePreviewTests(unittest.TestCase):
    def test_preview(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertEqual([m.value for m in app.metric],['5','1'])
        self.assertTrue(any('التوصيل' in w.value for w in app.warning))
