import unittest
from streamlit.testing.v1 import AppTest
class QualityPreviewTests(unittest.TestCase):
    def test_coverage_gate(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any('مؤشر ESQI: غير متاح' in m.value for m in app.markdown))
        app.checkbox[0].check().run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any('مؤشر ESQI: 83.75' in m.value for m in app.markdown))

    def test_coverage_ledger_sector_views(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any('أيام التغطية المكتملة: 6/7' in m.value for m in app.markdown))
        self.assertTrue(any('سجلات الشكاوى لكل 1000 معاملة: غير متاح' in m.value for m in app.markdown))
        self.assertTrue(any('القطاع الحكومي: حجز المواعيد' in m.value for m in app.markdown))
        app.checkbox[0].check().run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any('أيام التغطية المكتملة: 7/7' in m.value for m in app.markdown))
        self.assertTrue(any('سجلات الشكاوى لكل 1000 معاملة: 8.0' in m.value for m in app.markdown))

    def test_exposure_comparison_and_volume_reversal(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any('اتجاه معدل الشكاوى: غير متاح' in m.value for m in app.markdown))
        self.assertTrue(any('مقارنة حجم المعاملات: غير متاحة' in m.value for m in app.markdown))
        app.checkbox[0].check().run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any('التغير في المعدل: -4.0 سجل لكل 1000 معاملة' in m.value for m in app.markdown))
        self.assertTrue(any('عدد سجلات الشكاوى: 12 ← 16' in m.value for m in app.markdown))
        self.assertTrue(any('المعدل لكل 1000 معاملة: 12.0 ← 8.0' in m.value for m in app.markdown))
        self.assertTrue(any('ارتفاع عدد الشكاوى لا يعني ارتفاع معدلها' in m.value for m in app.info))

    def test_evidence_linked_review_screen(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any('نمط منتشر عبر الأيام والرموز: التقييم متوقف لنقص التغطية' in m.value for m in app.markdown))
        app.checkbox[0].check().run()
        self.assertEqual(len(app.exception),0)
        for label in ('نمط منتشر عبر الأيام والرموز: مرشح للمراجعة فقط','ارتفاع الحجم فقط: لا يستوفي شروط الفرز',
                      'تكرار من رمز واحد: لا يستوفي شروط الفرز','تجمع في يوم واحد: لا يستوفي شروط الفرز'):
            self.assertTrue(any(label in m.value for m in app.markdown),label)

    def test_case_lifecycle_preview(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any('متابعة الحالة: بانتظار اكتمال التغطية' in m.value for m in app.markdown))
        app.checkbox[0].check().run()
        self.assertEqual(len(app.exception),0)
        for label in ('زمن الاستجابة الأولية: 2.0 ساعة','زمن تنفيذ الإجراء: 24.0 ساعة',
                      'معدل الشكاوى قبل الإجراء وبعده: 11.43 ← 2.86 لكل 1000 معاملة',
                      'زمن المتابعة حتى الإغلاق: 218.0 ساعة','حالة المتابعة: إغلاق بمحاكاة مراجعة بشرية',
                      'ارتفاع المعدل: الحالة تحتاج إلى متابعة','نقص تغطية المتابعة: الإغلاق محظور'):
            self.assertTrue(any(label in m.value for m in app.markdown),label)

    def test_repeated_case_preview(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertFalse(any('الإجراءات المقاسة: 2' in m.value for m in app.markdown))
        app.checkbox[0].check().run()
        self.assertEqual(len(app.exception),0)
        for label in ('خط الأساس ← الإجراء الأول ← الإجراء الثاني: 11.43 ← 14.29 ← 4.29 لكل 1000 معاملة',
                      'الإجراءات المقاسة: 2','تحسن جزئي فوق خط الأساس: تبقى الحالة مفتوحة',
                      'الإغلاق بعد الإجراء الثاني بمحاكاة مراجعة بشرية','نقص أدلة الإجراء الثاني: لا قياس جديد ولا إغلاق'):
            self.assertTrue(any(label in m.value for m in app.markdown),label)

    def test_case_store_preview(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertFalse(any('استعادة الحالة من SQLite: تطابق السجل' in m.value for m in app.markdown))
        app.checkbox[0].check().run()
        self.assertEqual(len(app.exception),0)
        for label in ('استعادة الحالة من SQLite: تطابق السجل','بعد الاستعادة: 2 إجراء مقاس، 9 حدثًا محفوظًا'):
            self.assertTrue(any(label in m.value for m in app.markdown),label)

    def test_case_recovery_preview(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertFalse(any('استعادة بعد انقطاع التأكيد: دون تكرار الحدث' in m.value for m in app.markdown))
        app.checkbox[0].check().run()
        self.assertEqual(len(app.exception),0)
        for label in ('استعادة بعد انقطاع التأكيد: دون تكرار الحدث','بصمة بيانات القياس: مرتبطة بالسجل'):
            self.assertTrue(any(label in m.value for m in app.markdown),label)

    def test_source_provenance_preview(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertFalse(any('ادعاء غير متحقق: لا يعتمد كدليل' in m.value for m in app.markdown))
        app.checkbox[0].check().run()
        self.assertEqual(len(app.exception),0)
        for label in ('ادعاء غير متحقق: لا يعتمد كدليل','التحقق من المنشأ لا يثبت صحة الادعاء',
                      'مصدر بانتظار مراجعة المحتوى: الفرز الموثق محظور',
                      'أدلة اجتازت محاكاة المراجعة: 1 مرشح للمراجعة فقط','سحب اعتماد المصدر: يمنع قبول الدليل',
                      'مؤهل لمراجعة التصنيف فقط: لا تدريب تلقائي'):
            self.assertTrue(any(label in m.value for m in app.markdown),label)

    def test_linked_provenance_preview(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertFalse(any('سجل المصادر والحالات: استعادة مشتركة من SQLite' in m.value for m in app.markdown))
        app.checkbox[0].check().run()
        self.assertEqual(len(app.exception),0)
        for label in ('سجل المصادر والحالات: استعادة مشتركة من SQLite',
                      'الحالات المتأثرة بسحب المصدر: 1 من 2',
                      'إعادة المراجعة مطلوبة دون تغيير الحالة التاريخية'):
            self.assertTrue(any(label in m.value for m in app.markdown),label)

    def test_rereview_preview(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertFalse(any('استبدال الدليل: إعادة تحقق' in m.value for m in app.markdown))
        app.checkbox[0].check().run()
        self.assertEqual(len(app.exception),0)
        for label in ('استبدال الدليل: إعادة تحقق مطابقة للقياس الأصلي','الحالات المحتاجة لإعادة المراجعة: 1 ← 0'):
            self.assertTrue(any(label in m.value for m in app.markdown),label)

    def test_correction_preview(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertFalse(any('تقييم مصحح مستقل:' in m.value for m in app.markdown))
        app.checkbox[0].check().run()
        self.assertEqual(len(app.exception),0)
        for label in ('تقييم مصحح مستقل: 11.43 ← 1.90 لكل 1000 معاملة','التقييم المصحح لا يستوفي شروط التصاعد، والحالة السابقة لا تُغلق تلقائياً'):
            self.assertTrue(any(label in m.value for m in app.markdown),label)

    def test_corrected_disposition_preview(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertFalse(any('التقييم المصحح المستوفي:' in m.value for m in app.markdown))
        app.checkbox[0].check().run()
        self.assertEqual(len(app.exception),0)
        for label in ('التقييم المصحح المستوفي: حالة جديدة واحدة بقرار صريح',
                      'التقييم المصحح غير المستوفي: لا حالة جديدة والسجل السابق محفوظ'):
            self.assertTrue(any(label in m.value for m in app.markdown),label)

    def test_multi_disposition_recovery_preview(self):
        app=AppTest.from_file('quality_lab/core_pipeline_preview.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertFalse(any('استعادة قرار التصحيح:' in m.value for m in app.markdown))
        app.checkbox[0].check().run()
        self.assertEqual(len(app.exception),0)
        for label in ('استعادة قرار التصحيح: حفظ واحد وتأكيد دون تكرار','سجل الاستعادة: 4 أحداث سابقة و1 حدث جديد'):
            self.assertTrue(any(label in m.value for m in app.markdown),label)
