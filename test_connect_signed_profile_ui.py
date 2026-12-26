import unittest
from streamlit.testing.v1 import AppTest

class SignedProfileUITests(unittest.TestCase):
    def test_roundtrip(self):
        app=AppTest.from_file("quality_lab/competitive_ui_preview.py",default_timeout=30).run()
        app.radio[0].set_value("تهيئة المنشأة").run()
        app.text_input(key="org_name").set_value("منشأة اختبار").run()
        app.button(key="signed_profile_test").click().run()
        self.assertFalse(app.exception)
        self.assertTrue(any("نجح الحفظ والاسترجاع بالهوية الموقعة" in x.value for x in app.success))

        self.assertTrue(any("تم اختبار حفظ 3 من الفروع المختارة" in x.value for x in app.caption))
