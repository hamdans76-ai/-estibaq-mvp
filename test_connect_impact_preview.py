import unittest
from streamlit.testing.v1 import AppTest

class ImpactPreviewTests(unittest.TestCase):
    def test_pulse_impact(self):
        app=AppTest.from_file("quality_lab/competitive_ui_preview.py",default_timeout=30).run()
        app.radio[0].set_value("التحقق والجودة").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value,"مفتوح")
        self.assertEqual(len(app.metric),3)
        app.checkbox(key="impact_connected").uncheck().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value,"مفتوح")
        self.assertEqual(len(app.metric),1)
        self.assertTrue(any("الخطر محفوظ" in w.value for w in app.warning))
        app.checkbox(key="impact_connected").check().run()
        app.checkbox(key="impact_complete").uncheck().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.metric),1)
        self.assertTrue(any("غير كافية" in w.value for w in app.info))
