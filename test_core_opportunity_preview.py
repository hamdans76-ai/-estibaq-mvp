import unittest
from streamlit.testing.v1 import AppTest
class OpportunityPreviewTests(unittest.TestCase):
    def test_opportunity(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any('الفرصة: جدولة التوصيل' in m.value for m in app.markdown))
        self.assertTrue(any('المشاركون المستقلون: 3 | القنوات: 2' in m.value for m in app.markdown))
        self.assertTrue(any('فرضية تحتاج إلى التحقق' in c.value for c in app.caption))
