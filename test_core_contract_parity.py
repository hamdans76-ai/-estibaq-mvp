import json
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from quality_lab.core_contract_parity import (
    Context,Result,freeze_manifest,private_inputs,freeze_capture,compare,FIELDS,LEGACY_MAIN
)
from quality_lab.core_contract_cli import execute,CONTEXT_FIELDS
from quality_lab.core_pair_csv import write_csv,EXCLUSION_FIELDS
from quality_lab.core_urgency_cli import CASE_FIELDS
from test_core_urgency_protocol import batch,CASES,EX,STEWARD

CANDIDATE="b"*40
CONTEXTS=tuple(Context(c.case_id,"قناة تجريبية","موقع افتراضي") for c in CASES)


def output(*,sentiment="سلبي",score=1):
    return dict(sanitized_text="نص اصطناعي محجوب",sentiment=sentiment,urgency_score=score,
                root_cause="سبب تجريبي",department="خدمة المستفيدين",
                early_warning=score>=8 or sentiment=="غاضب_جداً",
                executive_action="إجراء تجريبي",pr_draft=None)


class ContractTest(unittest.TestCase):
    def setUp(self):
        self.b=batch()
        self.m=freeze_manifest(self.b,self.b.sha256,CONTEXTS,steward=STEWARD,candidate_sha=CANDIDATE)
        self.pin=self.m.sha256
        self.results=tuple(Result(cid,sha,output(score=8 if i in (0,1,2) else 1))
                           for i,(cid,_,_,sha) in enumerate(self.m.inputs))

    def capture(self,arm,results=None,**kw):
        args=dict(steward=STEWARD,engine_sha=LEGACY_MAIN if arm=="legacy" else CANDIDATE,
                  capture_ref=arm,origin="fixture_only")
        args.update(kw)
        return freeze_capture(self.m,self.pin,arm,self.results if results is None else results,**args)

    def compare(self,old,new):
        return compare(self.m,self.pin,old,old.sha256,new,new.sha256,steward=STEWARD)

    def test_all_eight_fields_literal_match_never_approval(self):
        o,n=self.capture("legacy"),self.capture("candidate")
        r=self.compare(o,n)
        self.assertEqual(r["literal_equal_counts"],{k:5 for k in FIELDS})
        self.assertEqual(r["retained_warnings"],3)
        self.assertTrue(r["structurally_complete"])
        self.assertEqual(r["status"],"fixture_only")
        self.assertFalse(r["production_switch_authorized"])
        self.assertFalse(r["free_text_quality_verified"])
        self.assertEqual(r["semantic_pair_credit"],0)
        self.assertNotIn("سبب تجريبي",json.dumps(r,ensure_ascii=False))
        self.assertNotIn("نص اصطناعي",json.dumps(r,ensure_ascii=False))

    def test_missing_suppressed_and_unknown_distinct(self):
        new=(replace(self.results[0],output=output(score=1)),
             replace(self.results[1],output=None),
             replace(self.results[2],output={**output(score=8),"early_warning":False}),
             replace(self.results[3],output=output(sentiment="غاضب_جداً")),self.results[4])
        r=self.compare(self.capture("legacy"),self.capture("candidate",new))
        self.assertEqual(r["legacy_warnings"],3)
        self.assertEqual(r["suppressed_warnings"],1)
        self.assertEqual(r["candidate_unknown_for_legacy_warning"],2)
        self.assertEqual(r["added_warnings"],1)
        self.assertEqual(r["comparable"],3)
        self.assertEqual(r["state_counts"]["candidate"],{"valid":3,"missing":1,"invalid":1})
        self.assertFalse(r["structurally_complete"])

    def test_context_and_actual_input_hash_binding(self):
        c=replace(CONTEXTS[0],location="موقع مختلف")
        m=freeze_manifest(self.b,self.b.sha256,(c,*CONTEXTS[1:]),steward=STEWARD,candidate_sha=CANDIDATE)
        self.assertNotEqual(m.sha256,self.pin)
        self.assertNotEqual(m.inputs[0][3],self.m.inputs[0][3])
        with self.assertRaises(ValueError):
            freeze_capture(m,m.sha256,"candidate",self.results,steward=STEWARD,
                           engine_sha=CANDIDATE,capture_ref="test",origin="fixture_only")

    def test_invalid_or_incomplete_context(self):
        for contexts in (CONTEXTS[:-1],CONTEXTS+(CONTEXTS[0],),
                          (replace(CONTEXTS[0],source=""),*CONTEXTS[1:])):
            with self.assertRaises(ValueError):
                freeze_manifest(self.b,self.b.sha256,contexts,steward=STEWARD,candidate_sha=CANDIDATE)

    def test_explicit_missing_coverage_and_no_duplicate_input(self):
        for rows in (self.results[:-1],self.results+(self.results[0],),
                     (replace(self.results[0],input_sha256="a"*64),*self.results[1:])):
            with self.assertRaises(ValueError):
                self.capture("candidate",rows)

    def test_invalid_legacy_contract_fields_counted(self):
        for field,v in (("urgency_score",True),("sentiment","غير معروف"),("department","خارجي"),
                        ("root_cause",""),("pr_draft",{}),("sanitized_text",""),("early_warning",1)):
            row=replace(self.results[0],output={**self.results[0].output,field:v})
            n=self.capture("candidate",(row,*self.results[1:]))
            r=self.compare(self.capture("legacy"),n)
            self.assertEqual(r["invalid_field_counts"]["candidate"][field],1)
            self.assertEqual(r["candidate_unknown_for_legacy_warning"],1)

    def test_literal_difference_not_semantic_failure_or_proof(self):
        x={**self.results[0].output,"sanitized_text":"صياغة أخرى محجوبة","root_cause":"سبب آخر",
           "executive_action":"إجراء آخر","pr_draft":"مسودة"}
        r=self.compare(self.capture("legacy"),self.capture("candidate",
                       (replace(self.results[0],output=x),*self.results[1:])))
        self.assertEqual(r["literal_different_counts"]["root_cause"],1)
        self.assertEqual(r["literal_different_counts"]["pr_draft"],1)
        self.assertEqual(r["literal_equal_counts"]["early_warning"],5)
        self.assertTrue(r["structurally_complete"])
        self.assertFalse(r["free_text_quality_verified"])

    def test_version_fixture_and_scope_fail_closed(self):
        for kw in ({"engine_sha":LEGACY_MAIN},{"origin":"external_capture_unverified"}):
            with self.assertRaises(ValueError):
                self.capture("candidate",**kw)
        with self.assertRaises(PermissionError):
            self.capture("candidate",steward=replace(STEWARD,tenant="foreign"))
        with self.assertRaises(PermissionError):
            private_inputs(self.b,self.b.sha256,self.m,self.pin,steward=replace(STEWARD,person_id="foreign"))

    def test_tamper_pin_and_arm_binding(self):
        o,n=self.capture("legacy"),self.capture("candidate")
        with self.assertRaises(ValueError):
            compare(self.m,self.pin,o,o.sha256,n,"a"*64,steward=STEWARD)
        with self.assertRaises(ValueError):
            self.compare(n,o)
        with self.assertRaises(ValueError):
            self.compare(o,self.capture("candidate",capture_ref="legacy"))
        with self.assertRaises(ValueError):
            self.compare(o,replace(n,results=n.results[:-1]))

    def test_private_cli_full_workflow(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def put(name,value):
                f=root/name;f.write_text(json.dumps(value,ensure_ascii=False));f.chmod(0o600)
            put("urgency_config.json",dict(tenant="tenant",steward_id="steward",
                reviewer_ids=["review1","review2"],adjudicator_id="arb",model_author_ids=["model"],
                evidence_kind="fixture_only",independent_human_synthetic_only=True))
            write_csv(root,"urgency_cases.csv",CASE_FIELDS,[
                      {k:("true" if k=="rights_confirmed" else getattr(c,k)) for k in CASE_FIELDS} for c in CASES])
            write_csv(root,"exclusions.csv",EXCLUSION_FIELDS,[{k:getattr(x,k) for k in EXCLUSION_FIELDS} for x in EX])
            write_csv(root,"contract_contexts.csv",CONTEXT_FIELDS,[dict(case_id=x.case_id,source=x.source,
                      location=x.location) for x in CONTEXTS])
            kw=dict(candidate=CANDIDATE,urgency_pin=self.b.sha256)
            manifest=execute(root,"manifest",**kw)["contract_manifest_sha256"]
            self.assertEqual(manifest,self.pin)
            self.assertEqual((root/"private_contract_inputs.csv").stat().st_mode & 0o777,0o600)
            with self.assertRaises(FileExistsError):
                execute(root,"manifest",**kw)
            for arm,version in (("legacy",LEGACY_MAIN),("candidate",CANDIDATE)):
                put(arm+"_contract.json",dict(engine_sha=version,capture_ref=arm,origin="fixture_only",
                    rows=[dict(case_id=x.case_id,input_sha256=x.input_sha256,output=x.output) for x in self.results]))
            common=dict(**kw,manifest_pin=manifest)
            a=execute(root,"legacy",**common)["capture_sha256"]
            b=execute(root,"candidate",**common)["capture_sha256"]
            self.assertEqual(execute(root,"compare",**common,legacy_pin=a,candidate_pin=b)["comparable"],5)
            with self.assertRaises(ValueError):
                execute(root,"compare",**common,legacy_pin=a,candidate_pin="a"*64)

if __name__=="__main__":
    unittest.main()
