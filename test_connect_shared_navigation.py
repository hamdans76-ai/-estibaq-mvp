import unittest
from streamlit.testing.v1 import AppTest

class SharedNavigationTests(unittest.TestCase):
    def test_navigation_and_reset(self):
        app=AppTest.from_file("quality_lab/competitive_ui_preview.py",default_timeout=30).run()
        app.radio[0].set_value("الرصد الجغرافي").run()
        app.selectbox(key="geo_city").set_value("j").run()
        self.assertFalse(app.exception)
        app.radio[0].set_value("التحقق والجودة").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("لا حادث مطابق" in x.value for x in app.info))
        self.assertTrue(any("سياق الرصد المحفوظ | المدينة: جدة" in x.value for x in app.caption))
        app.radio[0].set_value("تهيئة المنشأة").run()
        next(x for x in app.button if x.label=="تطبيق نطاق الرصد التجريبي").click().run()
        self.assertFalse(app.exception)
        app.radio[0].set_value("التحقق والجودة").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value,"مفتوح")

    def test_header_reset(self):
        app=AppTest.from_file("quality_lab/competitive_ui_preview.py",default_timeout=30).run()
        app.radio[0].set_value("الرصد الجغرافي").run()
        app.selectbox(key="geo_city").set_value("j").run()
        app.radio[0].set_value("التحقق والجودة").run()
        self.assertTrue(any("لا حادث مطابق" in x.value for x in app.info))
        app.button(key="clear_shared_scope").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value,"مفتوح")

    def test_edit_scope_in_impact(self):
        app=AppTest.from_file("quality_lab/competitive_ui_preview.py",default_timeout=30).run()
        app.radio[0].set_value("التحقق والجودة").run()
        app.checkbox(key="impact_edit_scope").check().run()
        app.selectbox(key="geo_city").set_value("j").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("لا حادث مطابق" in x.value for x in app.info))
        app.button(key="clear_shared_scope").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value,"مفتوح")
