import json
import tempfile
import unittest
from pathlib import Path
from quality_lab.core_dialect_issue import inspect_dialect, issue_hint_v2, compare_dialect, load_dialect_challenge
from quality_lab.core_similarity_eval import Pair

class SaudiDialectIssueTests(unittest.TestCase):
    def test_implicit_context_required(self):
        self.assertEqual(issue_hint_v2("انلطعت انتظر المندوب"),"delivery_delay")
        self.assertEqual(issue_hint_v2("سحبوا علي خدمة العملاء"),"support_no_response")
        self.assertIsNone(issue_hint_v2("سحبوا علي"))
    def test_new_refund_and_page_vocabulary(self):
        self.assertEqual(issue_hint_v2("ما استرجعت قيمة الحجز"),"refund_pending")
        self.assertEqual(issue_hint_v2("الصفحة تتوقف"),"app_failure")
    def test_negation_and_resolution(self):
        for text in ("المنتج مو تالف","التطبيق ما يعلق","تم استرداد المبلغ",
                     "الطلب وصل قبل الموعد","لم يتأخر المندوب","ما انخصم مرتين"):
            with self.subTest(text=text):
                self.assertIsNone(issue_hint_v2(text))
    def test_mixed_and_hearsay(self):
        for text in ("الدعم سحبوا علي والمندوب تأخر","سمعت أن التطبيق يفصل",
                     "الطلب تأخر لكن جاء سالم"):
            self.assertIsNone(issue_hint_v2(text))
    def test_sarcasm_is_review_only(self):
        r=inspect_dialect("يا سلام انلطعت على المندوب")
        self.assertEqual(r["issue"],"delivery_delay")
        self.assertIn("possible_sarcasm_or_praise",r["signals"])
        self.assertTrue(r["review_only"])
        self.assertNotIn("sentiment",r)
    def test_metrics_same_embeddings(self):
        pairs=[Pair("p","انلطعت مع المندوب","ما وصل الطلب",True),
               Pair("n","الطلب متأخر","خصم المبلغ مرتين",False)]
        labels=[("delivery_delay","delivery_delay","implicit"),("delivery_delay","double_charge","difference")]
        calls=[]
        def encode(texts):
            calls.append(texts)
            return [[1,0] for _ in texts]
        r=compare_dialect(pairs,labels,encode)
        self.assertEqual(len(calls),1)
        self.assertEqual(r["v2"]["pair_flags"]["tp"],1)
        self.assertEqual(r["v2"]["pair_flags"]["fp"],0)
        self.assertFalse(r["auto_alert"])
    def test_invalid_labels_before_encoding(self):
        p=[Pair("x","a","b",True)]
        with self.assertRaises(ValueError):
            compare_dialect(p,[("delivery_delay","double_charge","bad")],lambda _: self.fail("encoded"))
    def test_unreviewed_provenance_and_overlap(self):
        rows=[dict(id="x",left="a",right="b",left_issue="delivery_delay",right_issue="delivery_delay",
                   same_issue=True,source="assistant_generated_synthetic",reviewed=False,synthetic=True,phenomenon="test"),
              dict(id="y",left="c",right="d",left_issue=None,right_issue="login_failure",
                   same_issue=False,source="assistant_generated_synthetic",reviewed=False,synthetic=True,phenomenon="test")]
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/"sample.jsonl"
            def write():
                path.write_text("\n".join(json.dumps(row) for row in rows),encoding="utf8")
            write()
            self.assertEqual(len(load_dialect_challenge(path,[])[0]),2)
            with self.assertRaises(ValueError):
                load_dialect_challenge(path,[],["a"])
            rows[0]["left_issue"]="invalid"
            write()
            with self.assertRaises(ValueError):
                load_dialect_challenge(path,[])
    def test_live_pair_blocked(self):
        with self.assertRaises(ValueError):
            compare_dialect([Pair("a","x","y",True,False)], [("delivery_delay","delivery_delay","test")],lambda _:self.fail("encoded"))
