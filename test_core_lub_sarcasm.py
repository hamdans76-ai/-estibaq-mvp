import unittest
import numpy as np
from quality_lab import core_lub_sarcasm as lab


class SarcasmRepairTest(unittest.TestCase):
    def test_metrics(self):
        m = lab.metrics([0, 0, 1, 1], [-1, 1, -1, 1], 0)
        self.assertEqual([m[k] for k in ("tn","fp","fn","tp")], [1,1,1,1])
        self.assertEqual(m["macro_f1"], .5)
        self.assertEqual(m["review_count"], 2)

    def test_majority_can_hide_failure(self):
        m = lab.metrics([0]*9+[1], [-1]*10, 0)
        self.assertEqual(m["accuracy"], .9)
        self.assertEqual(m["recall"], 0)
        self.assertLess(m["macro_f1"], .5)

    def test_selection_uses_oof_and_specificity(self):
        y = [0]*5+[1]*2
        s = [-1,-.9,-.8,-.7,.3,.2,.4]
        m = lab.select_threshold(y, s)
        self.assertGreaterEqual(m["specificity"], .8)
        self.assertEqual(m["recall"], 1)
        self.assertIn(m["threshold"], lab.THRESHOLDS)

    def test_no_feasible_threshold(self):
        self.assertIsNone(lab.select_threshold([0,1], [2,2]))

    def test_no_nonfinite(self):
        with self.assertRaises(ValueError):
            lab.metrics([0,1], [0,np.nan], 0)

    def test_overlap_refused(self):
        with self.assertRaises(ValueError):
            lab.evaluate([{"ID":"same"}],[{"ID":"same"}],"lex_text_context")

    def test_inner_cv_and_results(self):
        def make(start, n):
            return [dict(ID=str(i+start), Text=("ممتاز ساخر تأخير" if i%2 else "وصل تمام"),
                Context=("انتظار طويل" if i%2 else "خدمة جيدة"), Sarcasm=("نعم" if i%2 else "لا"))
                for i in range(n)]
        # Lab synthetic fixture only; not empirical evidence about LUB.
        out=lab.evaluate(make(0,20),make(100,8),"lex_text_context")
        self.assertEqual(out["training_positive"],10)
        self.assertEqual(out["test"]["plain"]["n"],8)
        self.assertEqual(out["threshold_selection"],"train_only_5fold")
        self.assertIsNotNone(out["test"]["balanced_oof"])


if __name__ == "__main__":
    unittest.main()
