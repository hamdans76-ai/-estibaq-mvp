from dataclasses import replace
from datetime import timedelta
import json
from secrets import token_bytes
import unittest

from quality_lab.core_engine_review import compare_engines, compare_result, rehearse_views, review_view
from quality_lab.core_membership import Membership
from quality_lab.core_scoped_pipeline import ScopeGrant, ScopedBatch, scoped_run
from test_core_scoped_pipeline import complaints, OWN, NOW, PRINCIPAL, ROLE, SIBLING


def fixture_rows(texts, sentiments=None, categories=None):
    return tuple(dict(r,text=t,
                      sentiment=sentiments[i] if sentiments else "negative",
                      category=categories[i] if categories else "delivery_delay")
                 for i,(r,t) in enumerate(zip(complaints(),texts)))


def cases():
    delivery="طلبي ما وصل"
    positive="التوصيل ممتاز"
    same=fixture_rows([delivery]*5)
    return (
        ("agree",same),
        ("legacy_only",fixture_rows([positive]*5)),
        ("text_only",fixture_rows([delivery]*5,["neutral"]*5)),
        ("different_count",fixture_rows([delivery]*3+[positive]*2)),
        ("unmapped_category",fixture_rows([delivery]*5,categories=["private-unmapped-label"]*5)),
        ("neither",fixture_rows([positive]*5,["positive"]*5)),
        ("conflict",same+(dict(same[0],text=positive),)),
        ("unconfirmed",fixture_rows(["هل طلبي ما وصل"]*5)),
    )


def evaluate(rows, *, scope=OWN, principal=PRINCIPAL, memberships=None, grants=None, provider=None,
             audit_sink=None):
    reads=[]
    audit=[]
    members=(Membership(PRINCIPAL,OWN.tenant,ROLE,NOW+timedelta(days=1)),)
    auth=(ScopeGrant(PRINCIPAL,OWN,NOW-timedelta(days=1),NOW+timedelta(days=1)),)
    def read(s,r):
        reads.append((s,r))
        return ScopedBatch(OWN,rows,())
    report=compare_engines(principal,scope,NOW,memberships=members if memberships is None else memberships,
        grants=auth if grants is None else grants,read_scoped=provider or read,
        audit_sink=audit_sink or audit.append,audit_key=token_bytes(32))
    return report,reads,audit


def review_matrix():
    outputs=[]
    for name, rows in cases():
        report,reads,audit=evaluate(rows)
        views=rehearse_views(report)
        if len(reads)!=1 or not views["exact_view_restoration"] or views["production_changed"]:
            raise RuntimeError("unexpected rehearsal result")
        if [a["outcome"] for a in audit]!=["attempt","authorized","completed"]:
            raise RuntimeError("unexpected audit")
        text=report["text"]
        outputs.append(dict(case=name,input_rows=len(rows),provider_reads=len(reads),
            legacy_known_groups=len(report["legacy"]["known_candidates"]),
            legacy_unmapped_groups=report["legacy"]["unmapped_candidate_groups"],
            text_groups=None if text["candidates"] is None else len(text["candidates"]),
            comparison_status=report["status"],relationships=None if report["comparison"] is None
                          else [r["relationship"] for r in report["comparison"]],
            exact_view_restoration=views["exact_view_restoration"],
            production_changed=views["production_changed"],audit_events=len(audit)))
    return dict(synthetic=True,cases=outputs,production_main_called=False,
                accuracy_established=False,external_calls=0)


class EngineReviewTests(unittest.TestCase):
    def test_matrix(self):
        result=review_matrix()
        by_name={r["case"]:r for r in result["cases"]}
        expected={"agree":["same_count_and_tier"],"legacy_only":["legacy_only"],
                  "text_only":["text_only"],"different_count":["different_count_or_tier"],
                  "unmapped_category":["text_only"],"neither":[],
                  "conflict":None,"unconfirmed":["legacy_only"]}
        self.assertEqual({k:v["relationships"] for k,v in by_name.items()},expected)
        self.assertEqual(by_name["unmapped_category"]["legacy_unmapped_groups"],1)
        self.assertEqual(by_name["conflict"]["comparison_status"],"not_comparable")
        self.assertTrue(all(r["exact_view_restoration"] for r in result["cases"]))

    def test_single_scope_read_and_pseudonymous_audit(self):
        report,reads,audit=evaluate(cases()[0][1])
        self.assertEqual(reads,[(OWN,ROLE)])
        self.assertEqual([a["outcome"] for a in audit],["attempt","authorized","completed"])
        for value in (OWN.tenant,PRINCIPAL,"same-token-0","طلبي ما وصل","shared-0"):
            self.assertNotIn(value,json.dumps(report,ensure_ascii=False))
            self.assertNotIn(value,json.dumps(audit,ensure_ascii=False))
        self.assertFalse(report["accuracy_established"])

    def test_agreement_does_not_claim_identity_or_accuracy(self):
        report,_,_=evaluate(cases()[0][1])
        row=report["comparison"][0]
        self.assertEqual(row["legacy"]["distinct_author_tokens"],5)
        self.assertEqual(row["text"]["distinct_author_tokens"],5)
        self.assertEqual(row["relationship"],"same_count_and_tier")
        self.assertFalse(report["production_switch_authorized"])

    def test_count_and_tier_differ(self):
        report,_,_=evaluate(cases()[3][1])
        row=report["comparison"][0]
        self.assertEqual((row["legacy"]["distinct_author_tokens"],row["legacy"]["tier"]),(5,"orange"))
        self.assertEqual((row["text"]["distinct_author_tokens"],row["text"]["tier"]),(3,"yellow"))

    def test_unmapped_label_not_disclosed(self):
        report,_,_=evaluate(cases()[4][1])
        self.assertNotIn("private-unmapped-label",json.dumps(report))
        self.assertEqual(report["legacy"]["unmapped_candidate_groups"],1)

    def test_blocked_candidate_is_not_empty_or_fallback(self):
        report,_,_=evaluate(cases()[6][1])
        views=rehearse_views(report)
        self.assertIsNone(report["comparison"])
        self.assertIsNone(views["candidate"]["text"]["candidates"])
        self.assertEqual(views["candidate"]["text"]["status"],"blocked")
        self.assertNotIn("legacy",views["candidate"])
        self.assertEqual(views["before"],views["rollback"])

    def test_view_projection_isolated_and_reversible(self):
        report,_,_=evaluate(cases()[0][1])
        views=rehearse_views(report)
        views["parallel"]["legacy"]["known_candidates"].clear()
        self.assertEqual(views["before"],views["rollback"])
        self.assertEqual(len(report["legacy"]["known_candidates"]),1)
        self.assertTrue(views["exact_view_restoration"])
        for mode in ("legacy_structured","parallel","text_review"):
            v=review_view(report,mode)
            self.assertFalse(v["auto_alert"])
            self.assertFalse(v["production_switch_authorized"])
        with self.assertRaises(ValueError):
            review_view(report,"production")

    def test_denied_before_provider_and_no_view(self):
        reads=[]
        def provider(s,r):
            reads.append(s)
            return ScopedBatch(OWN,(),())
        with self.assertRaises(PermissionError):
            evaluate(cases()[0][1],scope=SIBLING,provider=provider)
        with self.assertRaises(PermissionError):
            evaluate(cases()[0][1],grants=(),provider=provider)
        self.assertEqual(reads,[])

    def test_wrong_feed_and_audit_failures_block(self):
        def wrong(s,r):
            return ScopedBatch(SIBLING,(),())
        with self.assertRaises(RuntimeError):
            evaluate(cases()[0][1],provider=wrong)
        def deny_sink(event):
            if event["outcome"]=="completed":
                raise OSError("audit interrupted")
        with self.assertRaises(OSError):
            evaluate(cases()[0][1],audit_sink=deny_sink)

    def test_direct_or_unsafe_comparison_refused(self):
        with self.assertRaises(ValueError):
            compare_result({"synthetic":True})
        from quality_lab.core_pipeline import run
        raw=run(cases()[0][1],(),OWN.tenant,ROLE,NOW,text_risk_scope=OWN)
        with self.assertRaises(ValueError):
            compare_result(raw)
        report,_,_=evaluate(cases()[0][1])
        report["production_switch_authorized"]=True
        with self.assertRaises(ValueError):
            review_view(report,"parallel")

    def test_duplicate_ids_and_weekly_not_substituted(self):
        rows=cases()[0][1]
        report,_,_=evaluate(rows+(rows[0],))
        self.assertEqual(report["text"]["scoped_records"],5)
        self.assertIsNone(report["text"]["weekly_status"])
        self.assertFalse(report["legacy"]["historical_replacement_validated"])


if __name__=="__main__":
    unittest.main()
