import unittest
from quality_lab.core_similarity_eval import Pair, evaluate_pairs

class SimilarityEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.pairs = [Pair("p1","first","same",True), Pair("p2","first","other",False)]
    def test_metrics_and_scaling(self):
        values = {"first":[2,0], "same":[1,0], "other":[0,1]}
        result = evaluate_pairs(self.pairs, lambda texts:[values[t] for t in texts])
        self.assertEqual((result["tp"],result["fp"],result["tn"],result["fn"]), (1,0,1,0))
        self.assertEqual(result["f1"],1)
    def test_false_results_counted(self):
        values = {"first":[1,0], "same":[0,1], "other":[1,0]}
        result = evaluate_pairs(self.pairs, lambda texts:[values[t] for t in texts])
        self.assertEqual((result["tp"],result["fp"],result["tn"],result["fn"]), (0,1,0,1))
        self.assertEqual(result["f1"],0)
    def test_invalid_inputs_never_encoded(self):
        bad = [[], self.pairs[:1], self.pairs+[self.pairs[0]],
               self.pairs+[Pair("live","a","b",False,False)]]
        for pairs in bad:
            with self.subTest(pairs=pairs), self.assertRaises(ValueError):
                evaluate_pairs(pairs, lambda _:self.fail("invalid pair encoded"))
        for threshold in (True, 2, float("nan")):
            with self.subTest(threshold=threshold), self.assertRaises(ValueError):
                evaluate_pairs(self.pairs, lambda _:self.fail("invalid threshold encoded"), threshold)
    def test_invalid_vectors_fail_closed(self):
        for vectors in ([], [[0,0],[1,0],[1,0]], [[1,0],[1],[1,0]],
                        [[float("nan"),0],[1,0],[1,0]]):
            with self.subTest(vectors=vectors), self.assertRaises(ValueError):
                evaluate_pairs(self.pairs, lambda _:vectors)
