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

    def test_csv_journey(self):
        app=AppTest.from_file("quality_lab/competitive_ui_preview.py",default_timeout=30).run()
        app.radio[0].set_value("تهيئة المنشأة").run()
        app.selectbox(key="csv_branch").set_value("new_3").run()
        app.button(key="signed_csv_test").click().run()
        self.assertTrue(any("فرع الشكاوى المختار: الروضة" in x.value for x in app.caption))
        self.assertFalse(app.exception)
        self.assertTrue(any("نجح اختبار الاستيراد والتحليل المختبري" in x.value for x in app.success))
        metrics={x.label:x.value for x in app.metric}
        self.assertEqual(metrics["الشكاوى المقبولة"],"5")
        self.assertEqual(metrics["الشكاوى المكررة المستبعدة"],"5")
        self.assertGreaterEqual(int(metrics["مرشحات الإنذار للمراجعة"]),1)

        self.assertEqual(metrics["الإنذارات التي تمت مراجعتها"],"1")
        self.assertTrue(any("ليست قياس أثر فعلي" in x.value for x in app.caption))

    def test_csv_blocks_branch_mismatch(self):
        app=AppTest.from_file("quality_lab/competitive_ui_preview.py",default_timeout=30).run()
        app.radio[0].set_value("تهيئة المنشأة").run()
        app.number_input(key="org_count").set_value(4).run()
        self.assertFalse(app.exception)
        self.assertTrue(app.button(key="signed_csv_test").disabled)
