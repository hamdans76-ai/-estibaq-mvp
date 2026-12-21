import unittest
from streamlit.testing.v1 import AppTest
class DashboardStatesTests(unittest.TestCase):
    def test_states(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertEqual(len(app.table[0].value),6)
        self.assertTrue(any('التغطية التاريخية غير مؤكدة' in c.value for c in app.caption))
