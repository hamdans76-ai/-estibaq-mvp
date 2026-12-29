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

    def test_pulse_selection(self):
        app = AppTest.from_file("quality_lab/competitive_ui_preview.py", default_timeout=30).run()
        self.assertFalse(app.exception)
        self.assertEqual([m.value for m in app.metric], ["27","8","54"])
        app.selectbox[0].set_value("الفوترة").run()
        self.assertFalse(app.exception)
        self.assertEqual([m.value for m in app.metric], ["7","6","7"])
        self.assertTrue(any("غير معين" in m.value for m in app.markdown))
        self.assertTrue(any("المالية" in m.value for m in app.markdown))
        self.assertFalse(any("مدير العمليات" in m.value for m in app.markdown))


    def test_adaptive_tables(self):
        app = AppTest.from_file("quality_lab/competitive_ui_preview.py", default_timeout=30).run()
        app.radio[0].set_value("مركز الإنذار").run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.dataframe),2)
        metrics=app.dataframe[0].value
        self.assertEqual(list(metrics["إنذارات خاطئة"]),[2,2,0])
        failures=app.dataframe[1].value
        self.assertEqual(sum(failures["حالات فائتة"]),3)

    def test_connect_coverage(self):
        app = AppTest.from_file("quality_lab/competitive_ui_preview.py", default_timeout=30).run()
        app.radio[0].set_value("إدارة المنشأة").run()
        self.assertFalse(app.exception)
        self.assertEqual([m.value for m in app.metric], ["3 / 5","2 / 5"])
        self.assertTrue(any("60%" in m.value for m in app.markdown))
        self.assertTrue(any("40%" in m.value for m in app.markdown))
        self.assertTrue(any("لا تقيس" in w.value for w in app.warning))

    def test_geographic_scope(self):
        app=AppTest.from_file("quality_lab/competitive_ui_preview.py",default_timeout=30).run()
        app.radio[0].set_value("الرصد الجغرافي").run()
        self.assertFalse(app.exception)
        self.assertEqual([m.value for m in app.metric],["4 / 5","3 / 5"])
        app.selectbox[0].set_value("r").run()
        self.assertFalse(app.exception)
        self.assertEqual([m.value for m in app.metric],["4 / 4","3 / 4"])
        app.selectbox[1].set_value("r2").run()
        self.assertFalse(app.exception)
        self.assertEqual([m.value for m in app.metric],["3 / 3","2 / 3"])
        self.assertTrue(any("إشارة حرجة مركزية" in w.value for w in app.warning))
        app.selectbox[2].set_value("g2").run()
        self.assertFalse(app.exception)
        self.assertEqual([m.value for m in app.metric],["1 / 1","1 / 1"])
        self.assertFalse(app.warning)

    def test_onboarding_preview(self):
        app=AppTest.from_file("quality_lab/competitive_ui_preview.py",default_timeout=30).run()
        app.radio[0].set_value("تهيئة المنشأة").run()
        self.assertFalse(app.exception)
        self.assertEqual([m.value for m in app.metric],["1 / 3","1 / 3"])
        app.checkbox[4].check().run()
        self.assertEqual([m.value for m in app.metric],["2 / 3","2 / 3"])
        app.checkbox[5].check().run()
        self.assertFalse(app.exception)
        self.assertEqual([m.value for m in app.metric],["2 / 3","2 / 3"])

    def test_onboarding_handoff(self):
        app=AppTest.from_file("quality_lab/competitive_ui_preview.py",default_timeout=30).run()
        app.radio[0].set_value("تهيئة المنشأة").run()
        app.checkbox[1].uncheck().run()
        app.checkbox[4].check().run()
        self.assertTrue(next(b for b in app.button if b.label=="تطبيق نطاق الرصد التجريبي").disabled)
        self.assertTrue(any("طابق عدد الفروع" in w.value for w in app.warning))
        app.number_input(key="org_count").set_value(2).run()
        self.assertFalse(app.exception)
        apply_button=next(b for b in app.button if b.label=="تطبيق نطاق الرصد التجريبي")
        self.assertFalse(apply_button.disabled)
        apply_button.click().run()
        self.assertFalse(app.exception)
        app.radio[0].set_value("الرصد الجغرافي").run()
        self.assertFalse(app.exception)
        self.assertEqual([m.value for m in app.metric],["2 / 3","2 / 3"])
        self.assertNotIn("النرجس",app.selectbox[1].options)
        self.assertTrue(any("الأدلة السابقة" in w.value for w in app.warning))
