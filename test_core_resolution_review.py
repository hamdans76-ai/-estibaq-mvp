import unittest
from quality_lab.core_resolution_review import inspect_request

class ResolutionReviewTests(unittest.TestCase):
    def test_explicit_requests_with_context(self):
        cases={
            "لو سمحتوا أبي ترجعون فلوسي":"refund_request",
            "أبي أعرف موعد طلبي":"delivery_status_request",
            "أرجو إصلاح التطبيق":"technical_repair_request",
            "أحتاج أحد من الدعم يرد":"support_response_request",
            "أبي استبدال الجهاز":"replacement_request",
            "أطلب إلغاء الحجز":"cancellation_request",
            "أبي مراجعة الخصم":"billing_review_request",
            "أبي توصلون طلبي":"delivery_completion_request",
        }
        for text,expected in cases.items():
            with self.subTest(text=text):
                r=inspect_request(text)
                self.assertEqual(r["requested_action"],expected)
                self.assertTrue(r["review_only"])
                self.assertIsNone(r["verified_severity"])
                self.assertTrue(r["proposal"]["requires_human_approval"])
                self.assertFalse(r["proposal"]["execution"])
                self.assertEqual(r["proposal"]["status"],"proposed_not_assigned")

    def test_issue_without_request_is_not_action(self):
        r=inspect_request("المندوب انلطعت عنده وما وصل الطلب")
        self.assertEqual(r["issue_hint"],"delivery_delay")
        self.assertIsNone(r["proposal"])
        self.assertIsNone(r["requested_action"])

    def test_polite_complaint_still_has_issue(self):
        r=inspect_request("يعطيكم العافية التطبيق يعلق")
        self.assertEqual(r["issue_hint"],"app_failure")
        self.assertIn("politeness_marker",r["signals"])
        self.assertIsNone(r["proposal"])

    def test_emphasis_not_verified_severity(self):
        r=inspect_request("والله كل شوي الدعم يطنش أبي أحد يرد")
        self.assertIn("emphasis_marker",r["signals"])
        self.assertEqual(r["requested_action"],"support_response_request")
        self.assertIsNone(r["verified_severity"])

    def test_negated_intent(self):
        for text in ("ما أبي استرجاع المبلغ","لا أريد إلغاء الطلب","أبي ما ترجعون فلوسي",
                     "أبي عدم إلغاء الحجز","ما أطلب إصلاح التطبيق"):
            self.assertIsNone(inspect_request(text)["proposal"])

    def test_reported_hypothetical_or_ambiguous(self):
        for text in ("سمعت أن العميل يبي استرجاع المبلغ","هل أطلب استرجاع المبلغ",
                     "لو أطلب إلغاء الحجز","قال العميل أبي مراجعة الخصم"):
            self.assertIsNone(inspect_request(text)["proposal"])

    def test_inquiry_not_refund_or_cancel(self):
        for text in ("أبي أعرف متى استرجع المبلغ","أبي استفسر عن إلغاء الحجز","أبي رد بخصوص المبلغ"):
            self.assertIsNone(inspect_request(text)["proposal"])

    def test_multiple_requests_uncertain(self):
        r=inspect_request("أبي استرجاع المبلغ وأبي إلغاء الحجز")
        self.assertIsNone(r["proposal"])
        self.assertEqual(r["reason"],"multiple_requests")

    def test_context_required(self):
        for text in ("أبي إصلاح","أبي مراجعة","استرجاع المبلغ","التطبيق ممتاز","يا سلام"):
            self.assertIsNone(inspect_request(text)["proposal"])

    def test_invalid_input(self):
        for text in (None,1,""," " ,"x"*2001):
            self.assertEqual(inspect_request(text)["reason"],"invalid_text")

if __name__=="__main__": unittest.main()
