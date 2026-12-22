import unittest
from unittest.mock import patch
from quality_lab.core_knowledge import Document
from quality_lab.core_retrieval_eval import evaluate


class RetrievalEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.docs = [
            Document("a", "refund", "استرداد المبلغ", frozenset({"analyst"})),
            Document("a", "delivery", "تسليم الطلب", frozenset({"analyst"})),
            Document("b", "foreign", "سرية خارج النطاق", frozenset({"analyst"})),
            Document("a", "private", "بيانات للإدارة", frozenset({"admin"})),
            Document("a", "live", "بيانات فعلية", frozenset({"analyst"}), False),
        ]

    def test_three_modes_and_metrics(self):
        calls = []
        def encoder(texts):
            calls.append(list(texts))
            self.assertNotIn("سرية خارج النطاق", texts)
            self.assertNotIn("بيانات للإدارة", texts)
            self.assertNotIn("بيانات فعلية", texts)
            return [[1.0, 0.0] for _ in texts]
        result = evaluate(self.docs, [("استرداد", "refund")], "a", {"analyst"}, encoder)
        self.assertEqual(set(result), {"lexical", "dense", "hybrid"})
        self.assertEqual(result["lexical"]["recall_at_1"], 1.0)
        self.assertEqual(result["dense"]["recall_at_k"], 1.0)
        self.assertEqual(result["hybrid"]["mrr_at_k"], 1.0)
        self.assertTrue(calls)
        self.assertEqual(result["dense"]["status"], "synthetic_diagnostic")

    def test_no_authorized_documents_does_not_encode(self):
        result = evaluate(
            [Document("b", "foreign", "secret", frozenset({"analyst"}))],
            [("استرداد", "foreign")], "a", {"analyst"},
            lambda _: self.fail("unauthorized encoder call"),
        )
        for item in result.values():
            self.assertEqual(item["recall_at_1"], 0.0)

    def test_invalid_input_rejected(self):
        for cases, k in (([], 3), ([("", "refund")], 3),
                         ([("x", "refund"), ("x", "delivery")], 3),
                         ([("x", "refund")], 0),
                         ([("x", "refund")], True)):
            with self.subTest(cases=cases, k=k):
                with self.assertRaises(ValueError):
                    evaluate(self.docs, cases, "a", {"analyst"},
                             lambda _: self.fail("should not encode"), k)

    def test_wrong_tenant_target_has_no_recall(self):
        result = evaluate(self.docs, [("سرية", "foreign")], "a", {"analyst"},
                          lambda texts: [[1.0, 0.0] for _ in texts])
        for item in result.values():
            self.assertEqual(item["recall_at_k"], 0.0)

    def test_reject_unauthorized_evidence_even_if_expected(self):
        for source, evidence in (("foreign", "سرية خارج النطاق"),
                                 ("refund", "بيانات للإدارة"),
                                 ("live", "بيانات فعلية")):
            with self.subTest(source=source), patch(
                "quality_lab.core_retrieval_eval.retrieve",
                return_value=[dict(source=source, evidence=evidence)],
            ):
                with self.assertRaises(PermissionError):
                    evaluate(self.docs, [("استرداد", source)], "a", {"analyst"},
                             lambda _: self.fail("must fail before encoding"))
