import unittest
import numpy as np
from quality_lab.core_arbanking_retrieval import stratified,intent_scores,ranks,fusion,metrics,compare

class AcademicRetrievalTests(unittest.TestCase):
    def test_stratified_reproducible(self):
        rows=[("a","x"),("b","x"),("c","y"),("d","y")]
        self.assertEqual(stratified(rows,["x","y"],1,"train"),
                         stratified(list(reversed(rows)),["y","x"],1,"train"))
    def test_insufficient_raises(self):
        with self.assertRaises(ValueError):
            stratified([("a","x"),("b","y")],["x","y"],2,"test")
    def test_duplicate_raises(self):
        with self.assertRaises(ValueError):
            stratified([("a","x"),("a","x")],["x"],1,"test")
    def test_aggregate_best_score_per_intent(self):
        np.testing.assert_allclose(intent_scores([[.2,.8,.5]],["a","a","b"],["a","b"]),[[.8,.5]])
    def test_nonfinite_rejected(self):
        with self.assertRaises(ValueError):
            intent_scores([[float("nan")]],["a"],["a"])
    def test_tie_deterministic(self):
        np.testing.assert_array_equal(ranks([[.5,.5,.1]]),[[0,1,2]])
    def test_bad_fusion_rejected(self):
        with self.assertRaises(ValueError):
            fusion([[0,0]],[[0,1]])
    def test_recall_mrr(self):
        m=metrics([[0,1,2],[0,2,1]],["a","b"],["a","b","c"])
        self.assertEqual(m["correct_at_1"],1)
        self.assertEqual(m["recall_at_1"],.5)
        self.assertEqual(m["recall_at_3"],1)
        self.assertAlmostEqual(m["mrr_at_3"],2/3)
    def test_same_inputs_encode_once(self):
        calls=[]
        def fake(texts):
            calls.append(texts)
            return [[1,0],[0,1],[1,0],[0,1]]
        r=compare([("card problem","a"),("cash issue","b")],[("card delay","a"),("cash refund","b")],["a","b"],fake)
        self.assertEqual(len(calls),1)
        self.assertEqual(r["retrieval"]["bge_dense"]["recall_at_1"],1)
    def test_overlap_blocks_callback(self):
        with self.assertRaises(ValueError):
            compare([("a","x")],[("a","x")],["x"],lambda _: self.fail("encoded overlapping rows"))
