from dataclasses import replace
from datetime import timedelta
import json
from secrets import token_bytes
import unittest

from quality_lab.core_gradual_integration import (
    IntegrationBatch, LegacyFeedback, legacy_payload, parallel_review, record_digest,
)
from quality_lab.core_membership import Membership
from quality_lab.core_scoped_pipeline import ScopedBatch, ScopeGrant
from test_core_scoped_pipeline import NOW, OWN, PRINCIPAL, ROLE, SIBLING, complaints


def feedback(row, sentiment="محايد", score=1):
    return LegacyFeedback(row["scope"],row["source_id"],record_digest(row),row["text"],sentiment,score,
                          "خدمة المستفيدين","synthetic-cause","synthetic-action",None,
                          score>=8 or sentiment=="غاضب_جداً")


def fixture_cases():
    templates=complaints()
    cases=[
        ("single_legacy_high", "التوصيل ممتاز","محايد",8),
        ("single_legacy_angry","هل طلبي ما وصل","غاضب_جداً",1),
        ("single_new_safety","بلاغ عن حريق في الخدمة","محايد",1),
        ("both_urgent","بلاغ عن حريق في الخدمة","سلبي",9),
        ("below_threshold","التوصيل ممتاز","سلبي",7),
        ("missing_legacy","بلاغ عن حريق في الخدمة",None,None),
        ("financial_review","انخصم مرتين","سلبي",2),
        ("no_cue","الخدمة ممتازة","إيجابي",1),
    ]
    for name,text,sentiment,score in cases:
        r=dict(templates[0],text=text)
        yield name,IntegrationBatch(ScopedBatch(OWN,(r,),()),
                      () if sentiment is None else (feedback(r,sentiment,score),))
    rows=tuple(dict(r,text="طلبي ما وصل",sentiment="neutral",category="delivery_delay") for r in templates)
    yield "group_without_individual_warning",IntegrationBatch(ScopedBatch(OWN,rows,()),
                                     tuple(feedback(r,"محايد",1) for r in rows))


def run_batch(batch, *, scope=OWN, grants=None, provider=None, audit_sink=None):
    reads=[]
    audit=[]
    def read(s, roles):
        reads.append(s)
        return batch
    members=(Membership(PRINCIPAL,OWN.tenant,ROLE,NOW+timedelta(days=1)),)
    auth=(ScopeGrant(PRINCIPAL,OWN,NOW-timedelta(days=1),NOW+timedelta(days=1)),)
    report=parallel_review(PRINCIPAL,scope,NOW,memberships=members,grants=auth if grants is None else grants,
                      read_integrated=provider or read,audit_sink=audit_sink or audit.append,audit_key=token_bytes(32))
    return report,reads,audit


def integration_matrix():
    records=[]
    for name,batch in fixture_cases():
        result,reads,audit=run_batch(batch)
        counts=result["counts"]
        text=result["group_review"]["text"]
        if (len(reads)!=1 or len(audit)!=4 or result["production_switch_authorized"]
                or result["auto_alert"] or result["auto_escalation"]):
            raise RuntimeError("unexpected parallel integration result")
        expected=sum(r.early_warning for r in batch.legacy)
        if counts["known_legacy_warnings"]!=expected:
            raise RuntimeError("legacy warning count changed")
        records.append(dict(case=name,input_records=len(batch.scoped.rows),
                            known_legacy_warnings=counts["known_legacy_warnings"],
                            legacy_missing=counts["legacy_missing"],
                            text_urgent_cues=counts["individual_urgent_review_cues"],
                            individual_review_required=counts["combined_review_required"],
                            new_group_candidates=len(text["candidates"]),
                            provider_reads=len(reads),audit_events=len(audit),
                            auto_alert=result["auto_alert"],status=result["status"]))
    return dict(synthetic=True,cases=records,total_records=sum(r["input_records"] for r in records),
                legacy_warning_flags_preserved=sum(r["known_legacy_warnings"] for r in records),
                missing_legacy_records=sum(r["legacy_missing"] for r in records),
                provider_reads=sum(r["provider_reads"] for r in records),
                audit_events=sum(r["audit_events"] for r in records),
                external_calls=0,production_changed=False,accuracy_established=False)


class GradualIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.batches=dict(fixture_cases())
        self.batch=self.batches["single_legacy_high"]

    def test_matrix_expected_outputs(self):
        summary=integration_matrix()
        results={r["case"]:r for r in summary["cases"]}
        self.assertEqual(summary["total_records"],13)
        self.assertEqual(summary["legacy_warning_flags_preserved"],3)
        self.assertEqual(summary["missing_legacy_records"],1)
        self.assertEqual(summary["provider_reads"],9)
        for name in ("single_legacy_high","single_legacy_angry","both_urgent"):
            self.assertEqual(results[name]["known_legacy_warnings"],1)
            self.assertEqual(results[name]["individual_review_required"],1)
        for name in ("single_new_safety","both_urgent","missing_legacy"):
            self.assertEqual(results[name]["text_urgent_cues"],1)
        self.assertEqual(results["group_without_individual_warning"]["new_group_candidates"],1)
        self.assertEqual(results["group_without_individual_warning"]["known_legacy_warnings"],0)
        self.assertEqual(results["below_threshold"]["known_legacy_warnings"],0)
        self.assertTrue(all(not r["auto_alert"] for r in summary["cases"]))

    def test_exact_original_output_contract(self):
        row=self.batch.scoped.rows[0]
        rec=self.batch.legacy[0]
        payload=legacy_payload(rec,row)
        self.assertEqual(payload,dict(sanitized_text=row["text"],sentiment="محايد",
            urgency_score=8,department="خدمة المستفيدين",root_cause="synthetic-cause",
            executive_action="synthetic-action",pr_draft=None,early_warning=True))
        self.assertEqual(rec, self.batch.legacy[0])

    def test_all_40_normalized_warning_threshold_combinations(self):
        row=self.batch.scoped.rows[0]
        for sentiment in ("غاضب_جداً","سلبي","محايد","إيجابي"):
            for score in range(1,11):
                rec=feedback(row,sentiment,score)
                result,_,_=run_batch(replace(self.batch,legacy=(rec,)))
                self.assertEqual(result["cases"][0]["legacy_warning"],score>=8 or sentiment=="غاضب_جداً")
                self.assertEqual(result["cases"][0]["legacy"]["urgency_score"],score)

    def test_missing_legacy_is_unknown_not_no_warning(self):
        result,_,_=run_batch(self.batches["missing_legacy"])
        case=result["cases"][0]
        self.assertIsNone(case["legacy_warning"])
        self.assertIsNone(case["legacy"])
        self.assertTrue(case["text_urgent_review"])
        self.assertTrue(case["review_required"])
        self.assertEqual(result["status"],"legacy_incomplete")
        self.assertFalse(result["legacy_complete"])

    def test_new_individual_cue_does_not_fabricate_score_or_alert(self):
        result,_,_=run_batch(self.batches["single_new_safety"])
        case=result["cases"][0]
        self.assertEqual(case["legacy"]["urgency_score"],1)
        self.assertFalse(case["legacy_warning"])
        self.assertTrue(case["text_urgent_review"])
        self.assertIsNone(case["verified_severity"])
        self.assertEqual(case["individual_text_cues"],["safety"])
        self.assertEqual(result["group_review"]["text"]["candidates"],[])

    def test_disagreeing_or_abstaining_group_cannot_suppress_legacy(self):
        for name in ("single_legacy_high","single_legacy_angry"):
            result,_,_=run_batch(self.batches[name])
            self.assertEqual(result["group_review"]["text"]["candidates"],[])
            self.assertTrue(result["cases"][0]["legacy_warning"])
            self.assertTrue(result["cases"][0]["review_required"])

    def test_wrong_digest_and_invalid_legacy_contract_rejected(self):
        rec=self.batch.legacy[0]
        for bad in (replace(rec,record_digest="0"*64),replace(rec,scope=SIBLING),
                    replace(rec,urgency_score=True),replace(rec,urgency_score=11),
                    replace(rec,early_warning=False),replace(rec,sentiment="negative"),
                    replace(rec,sanitized_text="wrong"),replace(rec,department="wrong")):
            with self.assertRaisesRegex(RuntimeError,"^scoped pipeline unavailable$"):
                run_batch(replace(self.batch,legacy=(bad,)))

    def test_duplicate_or_unmatched_legacy_rejected(self):
        rec=self.batch.legacy[0]
        for supplied in ((rec,rec),(replace(rec,source_id="unmatched"),)):
            with self.assertRaises(RuntimeError):
                run_batch(replace(self.batch,legacy=supplied))

    def test_exact_duplicate_not_double_counted(self):
        row=self.batch.scoped.rows[0]
        result,_,_=run_batch(replace(self.batch,scoped=replace(self.batch.scoped,rows=(row,row))))
        self.assertEqual(result["counts"]["accepted"],1)
        self.assertEqual(result["counts"]["known_legacy_warnings"],1)

    def test_conflicting_complaints_refuse_apparently_complete_report(self):
        row=self.batch.scoped.rows[0]
        batch=replace(self.batch,scoped=replace(self.batch.scoped,rows=(row,dict(row,text="other"))))
        with self.assertRaisesRegex(RuntimeError,"^scoped pipeline unavailable$"):
            run_batch(batch)

    def test_denied_before_combined_feed(self):
        reads=[]
        def provider(s,r):
            reads.append(s)
            return self.batch
        for kwargs in (dict(scope=SIBLING),dict(grants=())):
            with self.assertRaises(PermissionError):
                run_batch(self.batch,provider=provider,**kwargs)
        self.assertEqual(reads,[])

    def test_audit_and_projection_do_not_emit_raw_text(self):
        result,reads,audit=run_batch(self.batch)
        self.assertEqual(reads,[OWN])
        self.assertEqual(len(audit),4)
        self.assertEqual(audit[-1]["action"],"integrated_review_access")
        serialized=json.dumps([result,audit],ensure_ascii=False)
        for private in (PRINCIPAL,OWN.tenant,"shared-0","التوصيل ممتاز","synthetic-cause","synthetic-action"):
            self.assertNotIn(private,serialized)

    def test_final_composed_audit_failure_blocks_delivery(self):
        def fail(event):
            if event["action"]=="integrated_review_access":
                raise OSError("audit store unavailable")
        with self.assertRaises(OSError):
            run_batch(self.batch,audit_sink=fail)

    def test_source_mutation_after_binding_does_not_change_snapshot(self):
        from unittest.mock import patch
        from quality_lab.core_scoped_pipeline import _validate_batch
        row=dict(self.batch.scoped.rows[0])
        batch=replace(self.batch,scoped=replace(self.batch.scoped,rows=(row,)))
        def mutate_then_validate(*args):
            row["text"]="بلاغ عن حريق في الخدمة"
            return _validate_batch(*args)
        with patch("quality_lab.core_scoped_pipeline._validate_batch",side_effect=mutate_then_validate):
            report,_,_=run_batch(batch)
        self.assertTrue(report["cases"][0]["legacy_warning"])
        self.assertFalse(report["cases"][0]["text_urgent_review"])

    def test_snapshot_metadata_change_blocks_legacy_association(self):
        row=self.batch.scoped.rows[0]
        inconsistent=replace(self.batch,scoped=replace(self.batch.scoped,rows=(dict(row,sentiment="positive"),)))
        with self.assertRaises(RuntimeError):
            run_batch(inconsistent)


if __name__=="__main__":
    unittest.main()
