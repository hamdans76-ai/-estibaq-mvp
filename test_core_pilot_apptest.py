import unittest
from streamlit.testing.v1 import AppTest


class PilotAppTests(unittest.TestCase):
    def test_default_blocks_and_sector_switch(self):
        app=AppTest.from_file("quality_lab/core_pilot_preview.py").run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any("المقارنة النهائية غير متاحة" in e.value for e in app.info))
        app.selectbox[0].set_value("القطاع الحكومي").run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any("خدمة المواعيد" in e.value for e in app.caption))

    def test_complete_then_denied_no_stale_measurements(self):
        app=AppTest.from_file("quality_lab/core_pilot_preview.py").run()
        app.selectbox[1].set_value("تغطية مكتملة").run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any("0.00 نقطة مئوية" in e.value for e in app.markdown))
        app.selectbox[1].set_value("صلاحية العرض غير كافية").run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any("الوصول محظور" in e.value for e in app.error))
        self.assertFalse(any("مقارنة الفترتين" in e.value for e in app.subheader))

    def test_zero_and_inconsistent(self):
        app=AppTest.from_file("quality_lab/core_pilot_preview.py").run()
        app.selectbox[1].set_value("لا استجابات صالحة").run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any("الرضا لدى المستجيبين: غير متاح" in e.value for e in app.markdown))
        app.selectbox[1].set_value("تعارض في المقامات").run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any("القياس محظور: تعارض المقامات" in e.value for e in app.error))
        self.assertFalse(any("مقارنة الفترتين" in e.value for e in app.subheader))
