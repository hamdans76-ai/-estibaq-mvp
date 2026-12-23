import json
import unittest
from dataclasses import replace
from quality_lab.core_pair_holdout import (
    Principal, Exclusion, Case, Label, freeze, blind_packet, record_review, finalize,
    evaluate, MODEL_REVISION, WEIGHTS_SHA256,
)


class PairHoldoutTests(unittest.TestCase):
    def setUp(self):
        self.steward = Principal("lab-a","steward",frozenset({"data_steward"}))
        self.r1 = Principal("lab-a","reviewer1",frozenset({"model_reviewer"}))
        self.r2 = Principal("lab-a","reviewer2",frozenset({"model_reviewer"}))
        self.adj = Principal("lab-a","adjudicator",frozenset({"adjudicator"}))
        self.evaluator = Principal("lab-a","model-author",frozenset({"model_evaluator"}))
        self.exclusions = [
            Exclusion("training","train-1","train-g","هذا تدريب تجريبي"),
            Exclusion("development","dev-1","dev-g","نص تطوير قديم"),
            Exclusion("prior_evaluation","eval-1","eval-g","حالة تقييم سابق"),
        ]
        # All examples and identities are fabricated test fixtures, not independent human reviews.
        self.cases = [
            Case("lab-a","p","المندوب تأخر اليوم","الشحن طول علينا","g1","g2","fixture-a","fixture-writer",True),
            Case("lab-a","n","الدعم ما أحد يرد","خصموا المبلغ مرتين","g3","g4","fixture-a","fixture-writer",True),
            Case("lab-a","u","الموقع يتوقف","ما أدري وش صار","g5","g6","fixture-b","fixture-writer",True),
        ]
        self.labels = {
            "p":Label("delivery_delay","delivery_delay","same_issue"),
            "n":Label("support_no_response","double_charge","different_issue"),
            "u":Label("app_failure",None,"uncertain"),
        }

    def freeze(self,cases=None,exclusions=None,**kwargs):
        config=dict(steward=self.steward,reviewers=("reviewer1","reviewer2"),
                    adjudicator="adjudicator",model_authors=("model-author",))
        config.update(kwargs)
        return freeze(self.cases if cases is None else cases,self.exclusions if exclusions is None else exclusions,**config)

    def reviews(self,batch,second=None):
        return [record_review(batch,batch.manifest_sha256,c.case_id,
                              (second or self.labels)[c.case_id] if r==self.r2 else self.labels[c.case_id],
                              reviewer=r) for c in batch.cases for r in (self.r1,self.r2)]

    def gold(self,batch):
        return finalize(batch,batch.manifest_sha256,self.reviews(batch),{},adjudicator=self.adj)

    def evaluate(self,batch,gold,encoder,**kwargs):
        config=dict(evaluator=self.evaluator,model_revision=MODEL_REVISION,weights_sha256=WEIGHTS_SHA256)
        config.update(kwargs)
        return evaluate(batch,batch.manifest_sha256,gold,gold.gold_sha256,encoder,**config)

    def test_deterministic_freeze(self):
        self.assertEqual(self.freeze().manifest_sha256,self.freeze(self.cases[::-1],self.exclusions[::-1]).manifest_sha256)

    def test_blind_packet_only_three_fields(self):
        b=self.freeze()
        packet=blind_packet(b,b.manifest_sha256,reviewer=self.r1)
        self.assertEqual(len(packet),3)
        self.assertTrue(all(set(row)=={"case_id","left","right"} for row in packet))
        self.assertEqual(packet,blind_packet(b,b.manifest_sha256,reviewer=self.r2))

    def test_scope_role_and_assignment(self):
        b=self.freeze()
        for actor in (replace(self.r1,tenant="other"),replace(self.r1,roles=frozenset()),
                      replace(self.r1,person_id="unassigned")):
            with self.assertRaises(PermissionError):
                blind_packet(b,b.manifest_sha256,reviewer=actor)
        with self.assertRaises(PermissionError):
            self.freeze([replace(self.cases[0],tenant="other")])

    def test_reject_live_unconfirmed_or_model_author(self):
        for change in (dict(synthetic=False),dict(rights_confirmed=False),dict(source_kind="assistant_generated_synthetic"),
                       dict(author_id="model-author"),dict(author_id="reviewer1"),dict(split="training")):
            with self.assertRaises(ValueError):
                self.freeze([replace(self.cases[0],**change)])

    def test_exclusion_coverage_required(self):
        with self.assertRaises(ValueError):
            self.freeze(exclusions=self.exclusions[:2])

    def test_overlap_ids_groups_normalized_text(self):
        for change in (dict(case_id="train-1"),dict(left_group="dev-g"),
                       dict(right="حالة تَقييم سَابق"),dict(left=""),dict(right=self.cases[0].left)):
            with self.assertRaises(ValueError):
                self.freeze([replace(self.cases[0],**change)])
        with self.assertRaises(ValueError):
            self.freeze([self.cases[0],replace(self.cases[1],left_group="g1")])

    def test_distinct_roles(self):
        for config in (dict(reviewers=("reviewer1","reviewer1")),dict(adjudicator="reviewer2"),
                       dict(model_authors=("reviewer1",)),dict(model_authors=())):
            with self.assertRaises(ValueError):
                self.freeze(**config)

    def test_manifest_tamper(self):
        b=self.freeze()
        for bad,pin in ((b,"wrong"),(replace(b,cases=b.cases[:1]),b.manifest_sha256)):
            with self.assertRaises(ValueError):
                blind_packet(bad,pin,reviewer=self.r1)

    def test_label_consistency(self):
        b=self.freeze()
        for label in (Label(None,None,"same_issue"),Label("delivery_delay","delivery_delay","different_issue"),
                      Label("invented",None,"uncertain")):
            with self.assertRaises(ValueError):
                record_review(b,b.manifest_sha256,"p",label,reviewer=self.r1)

    def test_complete_two_distinct_reviews_required(self):
        b=self.freeze()
        rows=self.reviews(b)
        for invalid in (rows[:-1],rows+[rows[0]],rows[:-1]+[replace(rows[-1],manifest_sha256="foreign")]):
            with self.assertRaises(ValueError):
                finalize(b,b.manifest_sha256,invalid,{},adjudicator=self.adj)

    def test_adjudication_disagreements_preserved(self):
        b=self.freeze()
        alternate=dict(self.labels,p=Label("delivery_delay",None,"uncertain"))
        rows=self.reviews(b,alternate)
        with self.assertRaises(ValueError):
            finalize(b,b.manifest_sha256,rows,{},adjudicator=self.adj)
        with self.assertRaises(PermissionError):
            finalize(b,b.manifest_sha256,rows,{"p":self.labels["p"]},adjudicator=replace(self.adj,person_id="reviewer1"))
        gold=finalize(b,b.manifest_sha256,rows,{"p":self.labels["p"]},adjudicator=self.adj)
        self.assertEqual(gold.agreement_count,2)
        self.assertEqual(len(gold.reviews),6)
        self.assertEqual(dict(gold.labels)["p"],self.labels["p"])

    def test_aggregate_uncertain_separate_and_no_private_fields(self):
        b=self.freeze()
        calls=[]
        def encoder(texts):
            calls.append(texts)
            return [[1,0] for _ in texts] # not BGE-M3; synthetic unit-test stub
        result=self.evaluate(b,self.gold(b),encoder)
        self.assertEqual(len(calls),1)
        self.assertEqual(result["label_counts"],{"same_issue":1,"different_issue":1,"uncertain":1})
        self.assertEqual(result["v3"]["tp"],1)
        self.assertEqual(result["v3"]["tn"],1)
        self.assertEqual(result["v3"]["uncertain_count"],1)
        self.assertFalse(result["pilot_size_met"])
        self.assertTrue(result["no_auto_merge"])
        self.assertTrue(result["no_auto_alert"])
        payload=json.dumps(result,ensure_ascii=False)
        for c in self.cases:
            for private in (c.left,c.right,c.source_ref,c.author_id,c.left_group):
                self.assertNotIn(private,payload)

    def test_uncertain_flags_never_count_as_false_positive(self):
        cases=self.cases[:2]+[replace(self.cases[2],left="الدعم محد يرد",right="خدمة العملاء ما ردوا")]
        b=self.freeze(cases)
        self.labels["u"]=Label("support_no_response","support_no_response","uncertain")
        result=self.evaluate(b,self.gold(b),lambda texts:[[1,0] for _ in texts])
        self.assertEqual(result["v3"]["uncertain_flags"],1)
        self.assertEqual(result["v3"]["fp"],0)
        self.assertEqual(sum(result["v3"][k] for k in ("tp","tn","fp","fn")),2)
        self.assertEqual(result["source_count"],2)
        for metrics in result["baselines"].values():
            self.assertEqual(metrics["uncertain_count"],1)
            self.assertEqual(sum(metrics[k] for k in ("tp","tn","fp","fn")),2)
        self.assertEqual(result["baselines"]["dense"]["uncertain_flags"],1)

    def test_model_gold_and_evaluator_gates_before_encoder(self):
        b=self.freeze()
        gold=self.gold(b)
        never=lambda _:self.fail("encoder called before validation")
        for config in (dict(model_revision="wrong"),dict(weights_sha256="wrong")):
            with self.assertRaises(ValueError):
                self.evaluate(b,gold,never,**config)
        with self.assertRaises(PermissionError):
            self.evaluate(b,gold,never,evaluator=replace(self.evaluator,tenant="foreign"))
        with self.assertRaises(PermissionError):
            self.evaluate(b,gold,never,evaluator=replace(self.evaluator,person_id="reviewer1"))
        with self.assertRaises(ValueError):
            self.evaluate(b,replace(gold,agreement_count=0),never)

    def test_both_definite_classes_before_encoder(self):
        b=self.freeze()
        changed=dict(self.labels,n=Label("support_no_response",None,"uncertain"))
        rows=self.reviews(b,changed)
        gold=finalize(b,b.manifest_sha256,rows,{"n":changed["n"]},adjudicator=self.adj)
        with self.assertRaises(ValueError):
            self.evaluate(b,gold,lambda _:self.fail("encoded absent definite negative"))


if __name__=="__main__":
    unittest.main()
