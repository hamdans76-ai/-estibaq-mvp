from dataclasses import replace
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from quality_lab.core_pair_csv import write_csv
from quality_lab.core_urgency_protocol import (
    Principal, Exclusion, UrgencyCase, LegacyInput, freeze_cases,
    blind_packet, record_review, finalize, freeze_predictions, evaluate, wilson_lower, _sealed
)
from quality_lab.core_urgency_cli import execute, CASE_FIELDS, LEGACY_FIELDS, REVIEW_FIELDS
from quality_lab.core_pair_csv import EXCLUSION_FIELDS

STEWARD=Principal("tenant","steward",frozenset({"data_steward"}))
REV1=Principal("tenant","review1",frozenset({"model_reviewer"}))
REV2=Principal("tenant","review2",frozenset({"model_reviewer"}))
ADJ=Principal("tenant","arb",frozenset({"adjudicator"}))
SHA="a"*40
EX=tuple(Exclusion(p,"exclude"+str(i),"exgroup"+str(i),t)
         for i,(p,t) in enumerate(zip(("training","development","prior_evaluation"),
                    ("الموظف المباشر عالج المعاملة","الكاشير فتح صندوق الحسابات","خدمة توصيل إلى المنزل"))))
CASES=tuple(UrgencyCase("tenant",str(i),"group"+str(i),t,d,"src"+str(i),"author",True)
            for i,(t,d) in enumerate((
                ("صار حريق داخل المبنى","government"),("طلبات الدعم لم تصل حتى الآن","digital"),
                ("ما اقدر ادخل التطبيق وقت التسجيل","digital"),("تم خصم مكرر في حسابي","finance"),
                ("وجدت اصابة بعد استخدام السلعة","retail"))))
LABELS=("urgent_review","routine_review","urgent_review","uncertain","routine_review")
LEGACY=(LegacyInput("0","محايد",1),LegacyInput("1","إيجابي",1),LegacyInput("2",None,None),
        LegacyInput("3","غاضب_جداً",3),LegacyInput("4","سلبي",8))


def batch(cases=CASES,ex=EX,**kw):
    args=dict(steward=STEWARD,reviewers=("review1","review2"),adjudicator="arb",
              model_authors=("model",),evidence_kind="fixture_only")
    args.update(kw)
    return freeze_cases(cases,ex,**args)


def reviews(b,labels=LABELS):
    return tuple(record_review(b,b.sha256,c.case_id,label,reviewer=r)
                 for c,label in zip(b.cases,labels) for r in (REV1,REV2))


def gold(b):
    return finalize(b,b.sha256,reviews(b),{},adjudicator=ADJ)


def pred(b,legacy=LEGACY,**kw):
    args=dict(steward=STEWARD,candidate_sha=SHA,capture_ref="test",
              origin="fixture_only")
    args.update(kw)
    return freeze_predictions(b,b.sha256,legacy,**args)


def score(b,g,p,**kw):
    args=dict(candidate_sha=SHA,steward=STEWARD)
    args.update(kw)
    return evaluate(b,b.sha256,g,g.sha256,p,p.sha256,**args)


class UrgencyTest(unittest.TestCase):
    def test_three_arms_missing_uncertain_no_credit(self):
        b=batch(); report=score(b,gold(b),pred(b))
        self.assertEqual(report["status"],"fixture_only_not_independent")
        self.assertEqual(report["legacy_missing"],1)
        self.assertEqual(report["legacy_warnings_suppressed"],0)
        self.assertEqual(report["arms"]["legacy"]["urgent_missed"],2)
        self.assertEqual(report["arms"]["text"]["tp"],1)
        self.assertEqual(report["arms"]["parallel"]["urgent_abstained"],1)
        self.assertEqual(report["arms"]["parallel"]["uncertain_flags"],1)
        self.assertEqual(report["arms"]["parallel"]["fp"],1)
        self.assertEqual(report["semantic_pair_credit"],0)
        self.assertFalse(report["production_switch_authorized"])
        self.assertFalse(report["composition_met"])

    def test_scope_and_role(self):
        b=batch()
        for bad in (replace(REV1,tenant="foreign"),replace(REV1,roles=frozenset()),replace(REV1,person_id="other")):
            with self.assertRaises(PermissionError):
                blind_packet(b,b.sha256,reviewer=bad)
        with self.assertRaises(PermissionError):
            batch((replace(CASES[0],tenant="foreign"),))

    def test_no_metadata_or_prediction_in_packet(self):
        b=batch()
        for r in (REV1,REV2):
            self.assertEqual(set(blind_packet(b,b.sha256,reviewer=r)[0]),{"case_id","text"})

    def test_exclusion_and_duplicate_rejection(self):
        for bad in (replace(CASES[0],text=EX[0].text),replace(CASES[0],group_id=EX[0].group_id),
                    replace(CASES[0],text=CASES[1].text),replace(CASES[0],case_id=CASES[1].case_id)):
            with self.assertRaises(ValueError):
                batch((bad,*CASES[1:]))
        with self.assertRaises(ValueError):
            batch(ex=EX[:2])

    def test_near_duplicates(self):
        t="تعطلت صفحة طلب معلومات المعاملة الخاصة بالمواطن بعد تسجيل الدخول صباح اليوم"
        with self.assertRaises(ValueError):
            batch((replace(CASES[0],text=t),replace(CASES[1],text=t+" فقط")))

    def test_eligibility(self):
        for bad in (replace(CASES[0],synthetic=False),replace(CASES[0],rights_confirmed=False),
                    replace(CASES[0],author_id="model"),replace(CASES[0],author_id="review1")):
            with self.assertRaises(ValueError):
                batch((bad,))
        with self.assertRaises(ValueError):
            batch(reviewers=("review1","review1"))

    def test_disagreement_requires_exact_adjudication(self):
        b=batch()
        rr=list(reviews(b)); rr[0]=replace(rr[0],label="uncertain")
        for resolution in ({},{"0":"routine_review","1":"routine_review"}):
            with self.assertRaises(ValueError):
                finalize(b,b.sha256,rr,resolution,adjudicator=ADJ)
        g=finalize(b,b.sha256,rr,{"0":"routine_review"},adjudicator=ADJ)
        self.assertEqual(dict(g.labels)["0"],"routine_review")
        self.assertEqual(g.agreement_count,4)
        self.assertEqual(score(b,g,pred(b))["reviewer_exact_agreement"],.8)

    def test_incomplete_or_duplicate_reviews(self):
        b=batch(); rr=reviews(b)
        for bad in (rr[:-1],rr+(rr[0],), (replace(rr[0],manifest_sha256="wrong"),*rr[1:])):
            with self.assertRaises(ValueError):
                finalize(b,b.sha256,bad,{},adjudicator=ADJ)

    def test_pin_binding_and_agreement_integrity(self):
        b=batch(); g=gold(b); p=pred(b)
        with self.assertRaises(ValueError):
            evaluate(b,b.sha256,g,"wrong",p,p.sha256,candidate_sha=SHA,steward=STEWARD)
        with self.assertRaises(ValueError):
            score(b,g,p,candidate_sha="b"*40)
        with self.assertRaises(ValueError):
            score(b,_sealed(replace(g,agreement_count=0)),p)
        with self.assertRaises(ValueError):
            score(b,_sealed(replace(g,labels=(("0","routine_review"),*g.labels[1:]))),p)
        with self.assertRaises(ValueError):
            score(b,g,_sealed(replace(p,decisions=(("0",False,True,False),*p.decisions[1:]))))

    def test_invalid_missing_or_origin(self):
        b=batch()
        for values in (LEGACY[:-1],LEGACY+(LEGACY[0],), (replace(LEGACY[0],urgency_score=True),*LEGACY[1:]),
                       (replace(LEGACY[0],sentiment=None),*LEGACY[1:])):
            with self.assertRaises(ValueError):
                pred(b,values)
        with self.assertRaises(ValueError):
            pred(b,origin="external_capture_unverified")

    def test_wilson(self):
        self.assertIsNone(wilson_lower(0,0))
        self.assertAlmostEqual(wilson_lower(80,80),0.95418,places=4)
        self.assertLess(wilson_lower(76,80),.90)

    def test_full_fixture_composition_never_credit(self):
        # Deterministically distinct software fixture, not independent data.
        ids=tuple(str(i).zfill(3) for i in range(200))
        domains=("government","retail","finance","digital")
        cases=tuple(UrgencyCase("tenant",cid,"grp"+cid,
                      ("حريق " if i%5<2 else "معاملة ") + hashlib.sha256(cid.encode()).hexdigest(),
                      domains[(i//5)%4],"source"+cid,"author",True)
                    for i,cid in enumerate(ids))
        lb=tuple(("urgent_review","urgent_review","routine_review","routine_review","uncertain")[i%5] for i in range(200))
        inp=tuple(LegacyInput(cid,"محايد",1) for cid in ids)
        b=batch(cases); g=finalize(b,b.sha256,reviews(b,lb),{},adjudicator=ADJ)
        report=score(b,g,pred(b,inp))
        self.assertTrue(report["composition_met"])
        self.assertEqual(report["arms"]["parallel"]["tp"],80)
        self.assertFalse(report["diagnostic_floor_met"])
        self.assertFalse(report["independent_identity_verified"])

    def test_private_cli_end_to_end(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            conf=dict(tenant="tenant",steward_id="steward",reviewer_ids=["review1","review2"],
                      adjudicator_id="arb",model_author_ids=["model"],
                      evidence_kind="fixture_only",independent_human_synthetic_only=True)
            config=root/"urgency_config.json"
            config.write_text(json.dumps(conf)); config.chmod(0o600)
            write_csv(root,"urgency_cases.csv",CASE_FIELDS,[
                {k:("true" if k=="rights_confirmed" else getattr(c,k)) for k in CASE_FIELDS} for c in CASES])
            write_csv(root,"exclusions.csv",EXCLUSION_FIELDS,[
                {k:getattr(e,k) for k in EXCLUSION_FIELDS} for e in EX])
            write_csv(root,"legacy.csv",LEGACY_FIELDS,[
                dict(case_id=x.case_id,sentiment=x.sentiment or "",urgency_score=str(x.urgency_score or "")) for x in LEGACY])
            pin=execute(root,"packets")["manifest_sha256"]
            with self.assertRaises(FileExistsError):
                execute(root,"packets")
            p=execute(root,"predictions",pin=pin,candidate=SHA,capture_ref="fixture",origin="fixture_only")["prediction_sha256"]
            for i in (1,2):
                file=root/f"reviewer_{i}.csv"
                file.unlink()
                write_csv(root,file.name,REVIEW_FIELDS,[
                    dict(case_id=c.case_id,text=c.text,label=l) for c,l in zip(CASES,LABELS)])
            self.assertEqual(execute(root,"adjudication",pin=pin)["disagreements"],0)
            g=execute(root,"finalize",pin=pin)["gold_sha256"]
            r=execute(root,"evaluate",pin=pin,candidate=SHA,gold_pin=g,prediction_pin=p)
            self.assertEqual(r["cases"],5)
            self.assertFalse(r["production_switch_authorized"])
            self.assertEqual((root/"private_predictions.json").stat().st_mode & 0o777,0o600)
            config.chmod(0o644)
            with self.assertRaises(PermissionError):
                execute(root,"finalize",pin=pin)

if __name__=="__main__":
    unittest.main()
