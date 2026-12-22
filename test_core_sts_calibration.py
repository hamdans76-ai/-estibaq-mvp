import copy
import unittest
from quality_lab.core_external_sts import select,STSPair,canonical
from quality_lab.core_sts_calibration import NearIndex,split,score,choose,evaluate_policy,classification,fusion,THRESHOLDS


def fixture():
    chars="ابتثجحخدذرزسشصضطظعغفقكلمنهوي"
    out=[]
    for b,g in enumerate([.1,.3,.5,.7,.9]):
        for i in range(4):
            n=b*4+i
            # Distinct repeated letters plus unrelated second strings keep fixtures
            # separated without claiming realistic language or labels.
            a=chars[n]*10+" لفظ"
            z=chars[(n+1)%len(chars)]*10+" سياق"
            out.append(dict(sentence1=a,sentence2=z,score=g,langs="ar-ar"))
    return out


class STSCalibrationTests(unittest.TestCase):
    def test_near_index_detects_exact_and_lexical_near(self):
        t="وصلت الشحنة إلى المستودع في الموعد المحدد"
        ix=NearIndex([t])
        self.assertTrue(ix.contains(t))
        self.assertTrue(ix.contains(t+"!"))
        self.assertTrue(ix.contains(t+"د"))
        self.assertFalse(ix.contains("نسيت كلمة المرور الخاصة بحسابي"))

    def test_split_has_disjoint_previous_dev_test(self):
        rows=fixture()
        old,_,digest=select(rows,per_bin=1)
        dev,test,info=split(rows,[],per_bin=1,previous_per_bin=1,expected_previous=digest)
        groups=[{canonical(t) for p in ps for t in (p.left,p.right)} for ps in (old,dev,test)]
        self.assertEqual([len(g) for g in groups],[10,10,10])
        self.assertFalse(groups[0]&groups[1] or groups[0]&groups[2] or groups[1]&groups[2])
        self.assertEqual(info["development_n"],5)
        self.assertEqual(info["evaluation_n"],5)
        self.assertEqual(info["previous_digest"],digest)
        self.assertEqual(info["across_split_exact_overlap"],0)

    def test_split_manifest_stable_on_reverse_order(self):
        rows=fixture(); _,_,digest=select(rows,per_bin=1)
        a=split(rows,[],per_bin=1,previous_per_bin=1,expected_previous=digest)[2]
        b=split(rows[::-1],[],per_bin=1,previous_per_bin=1,expected_previous=digest)[2]
        self.assertEqual(a["development_digest"],b["development_digest"])
        self.assertEqual(a["evaluation_digest"],b["evaluation_digest"])

    def test_split_previous_mismatch_fails(self):
        with self.assertRaisesRegex(ValueError,"previous benchmark digest mismatch"):
            split(fixture(),[],per_bin=1,previous_per_bin=1,expected_previous="0"*64)

    def test_split_insufficient_fails(self):
        rows=fixture()[::4]; _,_,digest=select(rows,per_bin=1)
        with self.assertRaisesRegex(ValueError,"insufficient"):
            split(rows,[],per_bin=1,previous_per_bin=1,expected_previous=digest)

    def test_near_filter_excludes_rows_with_either_side(self):
        from quality_lab.core_sts_calibration import _filter
        t="وصلت الشحنة إلى المستودع في الموعد المحدد"
        rows=[dict(sentence1=t+"د",sentence2="نص آخر"),dict(sentence1="نص جديد",sentence2=t),
              dict(sentence1="مختلف تماما",sentence2="لا علاقة")]
        remaining,n=_filter(rows,[t])
        self.assertEqual(n,2)
        self.assertEqual(remaining,rows[2:])

    def test_score_validates_and_returns_vectors_without_text(self):
        p=[STSPair("ألف","باء",.1),STSPair("جيم","دال",.9)]
        result=score(p,lambda texts:[[1,0],[0,1],[1,0],[1,0]])
        self.assertEqual(result,([.1,.9],[0,0],[0,1],2))

    def test_score_rejects_reused_text_before_encoder(self):
        p=[STSPair("ألف","باء",.1),STSPair("الف","دال",.9)]
        def encode(t): self.fail("unexpected encoder")
        with self.assertRaisesRegex(ValueError,"reused"): score(p,encode)

    def test_invalid_encoder_count_dimension_and_norm(self):
        p=[STSPair("ألف","باء",.1)]
        for vectors in ([[1,0]],[[1,0],[1]],[[0,0],[0,0]]):
            with self.assertRaises(ValueError): score(p,lambda t:vectors)

    def test_classification_counts(self):
        x=classification([.1,.9,.95,.2],[.1,.9,.5,.85],.8)
        self.assertEqual((x["tp"],x["fp"],x["tn"],x["fn"],x["f1"]),(1,1,1,1,.5))

    def test_invalid_classification(self):
        for g,s,t in (([.9],[.9],.8),([0,1],[1],.8),([0,1],[0,float("nan")],.8),([0,1],[0,1],2)):
            with self.assertRaises(ValueError): classification(g,s,t)

    def test_choose_f1_ties_higher_threshold(self):
        policy=choose([0,0,.9,.9],[.1,.2,.8,.8],[.1,.2,.86,.88])
        self.assertEqual(policy["dense_threshold"],.86)
        self.assertEqual(policy["development_dense"]["f1"],1)
        self.assertEqual(policy["conservative_threshold"],.86)

    def test_choose_conservative_unavailable(self):
        policy=choose([0,0,0,.9],[.1]*4,[.9]*4)
        self.assertIsNone(policy["conservative_threshold"])

    def test_frozen_test_policy_not_refitted(self):
        policy=choose([0,0,.9,.9],[.1,.2,.8,.8],[.1,.2,.86,.88]); frozen=copy.deepcopy(policy)
        out=evaluate_policy([0,0,.9,.9],[.1,.2,.8,.8],[.2,.92,.72,.76],policy)
        self.assertEqual(policy,frozen)
        self.assertEqual(out["calibrated_dense"]["threshold"],.86)
        self.assertEqual(out["calibrated_dense"]["tp"],0)
        self.assertEqual(out["estibaq_independent_reviewed_pairs_added"],0)
        self.assertFalse(out["weights_trained"])

    def test_invalid_policy_rejected(self):
        policy=choose([0,1],[.1,.9],[.1,.9])
        policy["dense_threshold"]=.831
        with self.assertRaisesRegex(ValueError,"invalid frozen"): evaluate_policy([0,1],[.1,.9],[.1,.9],policy)

    def test_fusion_formula(self):
        self.assertEqual(fusion([.5,.2],[.5,-.3],.5),[.5,.1])
        with self.assertRaises(ValueError): fusion([1],[1],1.0)
