import json
import unittest
from pathlib import Path
from quality_lab.core_dialect_v3 import inspect_dialect_v3, issue_hint_v3, decision_v3, compare_v3
from quality_lab.core_dialect_issue import issue_hint_v2
from quality_lab.core_similarity_eval import Pair


class DialectV3Tests(unittest.TestCase):
    def test_known_failures_become_regressions(self):
        rows = {r["id"]: r for r in map(json.loads, Path("quality_lab/core_dialect_challenge.jsonl").read_text(encoding="utf8").splitlines())}
        for ident in ("sd01", "sd04", "sd06", "sd09", "sd18"):
            row = rows[ident]
            with self.subTest(ident=ident):
                self.assertEqual(issue_hint_v3(row["left"]), row["left_issue"])
                self.assertEqual(issue_hint_v3(row["right"]), row["right_issue"])
        self.assertEqual(issue_hint_v2(rows["sd18"]["left"]), "double_charge")

    def test_polarity_charge_minimal_pairs(self):
        for negative, actual in (
            ("ما خصموا قيمة الفاتورة مرتين", "خصموا قيمة الفاتورة مرتين"),
            ("لم يتم خصم المبلغ مرتين", "تم خصم المبلغ مرتين"),
            ("ما حصل خصم مكرر على بطاقتي", "حصل خصم مكرر على بطاقتي"),
            ("ما سحبوا من الحساب دبل", "سحبوا من الحساب دبل"),
            ("ما دفعنا نفس الفاتورة مرتين", "دفعنا نفس الفاتورة مرتين"),
        ):
            with self.subTest(text=negative):
                self.assertIsNone(issue_hint_v3(negative))
                self.assertEqual(issue_hint_v3(actual), "double_charge")

    def test_missing_service_is_still_a_complaint(self):
        for text, issue in (
            ("المندوب غاب ولا وصل الطرد", "delivery_delay"),
            ("موظفين الدعم ما أحد يرد", "support_no_response"),
            ("اتصلت عليهم ومحد يرد", "support_no_response"),
            ("منصة الحجز تفصل كل دقيقة", "app_failure"),
            ("فلوسي ما نزلت عقب الاسترداد", "refund_pending"),
            ("رمز التحقق ما وصل", "login_failure"),
        ):
            with self.subTest(text=text):
                self.assertEqual(issue_hint_v3(text), issue)

    def test_hypothetical_or_hearsay_abstains(self):
        for text in ("هل خصموا المبلغ مرتين", "لو المندوب تأخر وش نسوي",
                     "قرأت أن المنصة تفصل", "سمعت أن المتجر خصم المبلغ مرتين"):
            self.assertIsNone(issue_hint_v3(text))

    def test_no_context_and_mixed_abstain(self):
        for text in ("تفصل وتطلعني", "ما أحد يرد", "الطلب تأخر والدعم ما أحد يرد",
                     "وصل الجهاز وما كان تالف"):
            self.assertIsNone(issue_hint_v3(text))

    def test_sarcasm_stays_review_only(self):
        result = inspect_dialect_v3("يا سلام المنصة تفصل كل شوي")
        self.assertEqual(result["issue"], "app_failure")
        self.assertIn("possible_sarcasm_or_praise", result["signals"])
        self.assertTrue(result["review_only"])
        self.assertNotIn("sentiment", result)

    def test_decision_validates_floor_and_score(self):
        a, b = "الدعم محد يرد", "الدعم ما أحد يرد"
        self.assertEqual(decision_v3(a, b, .44)["decision"], "abstain")
        self.assertEqual(decision_v3(a, b, .45)["decision"], "review_candidate")
        for score in (True, float("nan"), float("inf"), "0.9", 2):
            with self.assertRaises(ValueError):
                decision_v3(a, b, score)

    def test_same_embeddings_and_known_diagnostic_label(self):
        pairs = [Pair("p", "منصة الحجز تفصل", "التطبيق يعلق", True),
                 Pair("n", "ما خصموا المبلغ مرتين", "خصموا المبلغ مرتين", False)]
        labels = [("app_failure", "app_failure", "technical"), (None, "double_charge", "polarity")]
        calls = []
        def encode(texts):
            calls.append(texts)
            return [[1, 0] for _ in texts]
        result = compare_v3(pairs, labels, encode)
        self.assertEqual(len(calls), 1)
        self.assertEqual(result["v3"]["pair_flags"]["fp"], 0)
        self.assertEqual(result["v3"]["pair_flags"]["tp"], 1)
        self.assertEqual(result["status"], "known_synthetic_regression_not_independent")
        self.assertFalse(result["auto_merge"])
        self.assertFalse(result["auto_alert"])

    def test_live_data_rejected_before_encoding(self):
        with self.assertRaises(ValueError):
            compare_v3([Pair("x", "a", "b", True, False)],
                       [("delivery_delay", "delivery_delay", "test")], lambda _: self.fail("encoded"))
