import unittest
from streamlit.testing.v1 import AppTest

class CompetitiveShowcaseTests(unittest.TestCase):
    def test_alert_center(self):
        app = AppTest.from_file("quality_lab/competitive_ui_preview.py", default_timeout=30).run()
        self.assertFalse(app.exception)
        app.radio[0].set_value("مركز الإنذار").run()
        self.assertFalse(app.exception)
        self.assertEqual([m.value for m in app.metric], ["2 / 2", "1 / 2"])
        self.assertEqual(len(app.table), 2)
        self.assertTrue(any("غير معايرة" in w.value for w in app.warning))
