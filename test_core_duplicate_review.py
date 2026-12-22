import json
import tempfile
import unittest
from pathlib import Path
from quality_lab.core_similarity_eval import Pair
from quality_lab.core_duplicate_review import issue_hint, review_decision, compare_review, load_forward_challenge

class DuplicateReviewTests(unittest.TestCase):
    def test_specific_issue(self):
        self.assertEqual(issue_hint("خصموا المبلغ مرتين"), "double_charge")
        self.assertEqual(issue_hint("الطلب ناقص قطعة"), "delivery_incomplete")
    def test_same_issue_candidate_not_merge(self):
        r=review_decision("ما وصلني الطلب","الشحنة متأخرة",.66)
        self.assertEqual(r["decision"],"review_candidate")
        self.assertNotIn("merge",r)
    def test_same_topic_different_issue_veto(self):
        self.assertEqual(review_decision("الطلب ناقص","المنتج مكسور",.95)["decision"],"different_issue")
    def test_ambiguous_and_negation_abstain(self):
        for left in ("الطلب تأخر والدعم ما رد","المنتج مو مكسور","ما فيه مشكلة"):
            self.assertEqual(review_decision(left,"المنتج مكسور",.99)["decision"],"abstain")
    def test_low_score_and_unknown_abstain(self):
        self.assertEqual(review_decision("الطلب تأخر","ما وصل الطرد",.2)["decision"],"abstain")
        self.assertEqual(review_decision("غير واضح","ما وصل الطرد",.99)["decision"],"abstain")
        with self.assertRaises(ValueError):
            review_decision("أ","ب",float("nan"))
    def test_compare_flags_and_abstentions(self):
        pairs=[Pair("p1","الطلب متأخر","الشحنة ما وصلت",True),
               Pair("p2","الطلب ناقص","المنتج مكسور",False),
               Pair("p3","عبارة غير واضحة","شكوى مجهولة",True)]
        r=compare_review(pairs,lambda texts:[[1,0] for _ in texts])
        self.assertFalse(r["auto_merge"])
        self.assertEqual(r["candidate"]["tp"],1)
        self.assertEqual(r["candidate"]["fp"],0)
        self.assertEqual(r["candidate"]["fn"],1)
        self.assertEqual(r["candidate"]["abstentions"],1)
    def test_live_pair_blocked_before_encoder(self):
        with self.assertRaises(ValueError):
            compare_review([Pair("p","a","b",True,False)],lambda _:self.fail("live encoded"))
    def test_challenge_metadata_and_overlap(self):
        base=[Pair("old","old text","old other",True)]
        rows=[dict(id="new1",left="old text",right="unique",same_issue=True,
                   source="assistant_generated_synthetic",reviewed=False,synthetic=True,phenomenon="test"),
              dict(id="new2",left="different",right="unique other",same_issue=False,
                   source="assistant_generated_synthetic",reviewed=False,synthetic=True,phenomenon="test")]
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"cases.jsonl"
            def write():
                path.write_text("\n".join(json.dumps(row) for row in rows),encoding="utf8")
            write()
            with self.assertRaises(ValueError):
                load_forward_challenge(path,base)
            rows[0]["left"]="new text"
            write()
            self.assertEqual(len(load_forward_challenge(path,base)),2)
            rows[0]["reviewed"]=True
            write()
            with self.assertRaises(ValueError):
                load_forward_challenge(path,base)
