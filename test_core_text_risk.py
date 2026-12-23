"""Known synthetic development contracts; not independent human evaluation."""
import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch

from quality_lab.core_alert_demo import example
from quality_lab.core_alert_review import MAX_ROWS
from quality_lab.core_pipeline import run
from quality_lab.core_text_risk import review_text_risk
from quality_lab.core_access import run_authorized
from quality_lab.service_quality import Scope, Snapshot


NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
SCOPE = Scope("lab-tenant", "delivery", "support")
ROLES = {"analyst"}


def row(index, text="طلبي ما وصل", **fields):
    value = dict(scope=SCOPE, tenant=SCOPE.tenant, source_type=SCOPE.channel,
                 source_id=f"fixture-{index}", kind="complaint", is_test=True,
                 text=text, author_token=f"author-{index}", published_at=NOW.isoformat())
    value.update(fields)
    return value


def review(rows, scope=SCOPE, now=NOW, **options):
    return review_text_risk(rows, scope, now, tenant=SCOPE.tenant, roles=ROLES, **options)


class TextRiskTests(unittest.TestCase):
    def test_no_upstream_labels_required(self):
        result = review([row(i) for i in range(5)])
        self.assertEqual(result["daily"]["text_candidates"], 5)
        self.assertEqual(result["daily"]["review_candidates"], [
            dict(issue="delivery_delay", distinct_author_tokens=5,
                 review_tier="orange", status="pending_human_review")])
        self.assertFalse(result["auto_alert"])
        self.assertFalse(result["auto_escalation"])
        self.assertFalse(result["forecast"])
        self.assertFalse(result["human_verified"])
        self.assertIsNone(result["weekly"])

    def test_malicious_upstream_labels_do_not_enter_text_route(self):
        rows = [row(i,"التوصيل ممتاز",sentiment="negative",category="delivery_delay",
                    urgency_score=10,evidence_status="verified") for i in range(5)]
        result=review(rows)
        self.assertEqual(result["daily"]["text_candidates"],0)
        self.assertEqual(result["daily"]["review_candidates"],[])
        # Positive text cannot be turned into a risk by metadata. Conversely, a
        # text candidate remains even if upstream incorrectly says positive.
        result=review([row(i,sentiment="positive",category="unrelated") for i in range(3)])
        self.assertEqual(result["daily"]["review_candidates"][0]["review_tier"],"yellow")

    def test_ambiguity_and_negation_abstain(self):
        phrases = ["يا سلام طلبي ما وصل", "هل طلبي ما وصل", "طلبي ما وصل لكن تم حل المشكلة",
                   "ما وصل الطلب حسب ما سمعت", "ماني راضي طلب التوصيل ما وصل والمبلغ انخصم مرتين",
                   "ماني راضي بس ما انخصم المبلغ مرتين", "لو تأخر الطلب", "ماني راضي",
                   "ماني راضي ابي الغاء الطلب", "", None]
        result=review([row(i,t) for i,t in enumerate(phrases)])
        self.assertEqual(result["daily"]["abstained"],len(phrases))
        self.assertEqual(result["daily"]["review_candidates"],[])

    def test_service_channel_and_tenant_isolation(self):
        other_service=replace(SCOPE,service="other")
        other_channel=replace(SCOPE,channel="x")
        other_tenant=replace(SCOPE,tenant="foreign")
        rows=[row(1), row(2,scope=other_service),row(3,scope=other_channel,source_type="x"),
              row(4,scope=other_tenant,tenant="foreign"),row(5,is_test=False),
              row(6,kind="suggestion"),row(7,source_type="x")]
        result=review(rows)
        self.assertEqual(result["daily"]["scoped_records"],1)
        self.assertEqual(result["daily"]["review_candidates"],[])

    def test_foreign_text_never_reaches_classifier(self):
        rows=[row(1),row(2,"foreign-content",scope=replace(SCOPE,service="other")),
              row(3,"foreign-tenant",tenant="foreign"),row(4,"non-test",is_test=False)]
        with patch("quality_lab.core_text_risk.analyze",return_value={
                "sentiment":"negative","status":"rule_only"}) as nlp:
            review(rows)
        nlp.assert_called_once_with("طلبي ما وصل")

    def test_duplicate_token_and_time_boundaries(self):
        first=row(1)
        rows=[first,dict(first),row(2,author_token=first["author_token"]),
              row(3,author_token=" "),row(4,author_token=None),
              row(5,published_at=(NOW-timedelta(hours=24,seconds=1)).isoformat()),
              row(6,published_at=(NOW+timedelta(seconds=1)).isoformat()),
              row(7,published_at=(NOW-timedelta(hours=24)).isoformat())]
        result=review(rows)
        self.assertEqual(result["scoped_exact_duplicates"],1)
        self.assertEqual(result["future_scoped_records"],1)
        self.assertEqual(result["daily"]["scoped_records"],5)
        self.assertEqual(result["daily"]["candidate_records_without_valid_token"],2)
        self.assertEqual(result["daily"]["review_candidates"],[])

    def test_conflict_blocks_instead_of_double_count(self):
        first=row(1)
        result=review([first,dict(first,text="ماني راضي طلبي ناقص"),row(2)])
        self.assertEqual(result["blocked_reason"],"conflicting_source_ids")
        self.assertIsNone(result["daily"])
        self.assertIsNone(result["weekly"])

    def test_invalid_exact_scope_id_and_time_block(self):
        self.assertEqual(review([row(1,source_id="")])["blocked_reason"],"invalid_source_id")
        self.assertEqual(review([row(1,published_at="2026-12-23")])["blocked_reason"],
                         "invalid_scoped_timestamp")
        self.assertEqual(review([row(1,published_at=None)])["blocked_reason"],
                         "invalid_scoped_timestamp")

    def test_access_and_option_validation(self):
        with self.assertRaises(PermissionError):
            review([],scope=replace(SCOPE,tenant="foreign"))
        with self.assertRaises(PermissionError):
            review_text_risk([],SCOPE,NOW,tenant=SCOPE.tenant,roles={"viewer"})
        with self.assertRaises(ValueError):
            review([],now=NOW.replace(tzinfo=None))
        with self.assertRaises(ValueError):
            review([],weekly_end=NOW.date())
        with self.assertRaises(ValueError):
            review([],ledger_rows=[],weekly_end=NOW.date()+timedelta(days=1))
        with self.assertRaises(ValueError):
            review([],scope=replace(SCOPE,channel="ministry_commerce"))
        with self.assertRaises(ValueError):
            review((row(i) for i in range(MAX_ROWS+1)))

    def test_pipeline_opt_in_default_unchanged_and_auth(self):
        rows=[row(i) for i in range(5)]
        baseline=run(rows,[],SCOPE.tenant,ROLES,NOW)
        self.assertNotIn("text_risk_review",baseline)
        result=run_authorized("lab-principal",SCOPE.tenant,lambda a,b:ROLES,
                              iter(rows),[],NOW,text_risk_scope=SCOPE)
        self.assertEqual(result["risk"],baseline["risk"])
        self.assertEqual(result["agents"],baseline["agents"])
        self.assertEqual(result["text_risk_review"]["daily"]["text_candidates"],5)
        with self.assertRaises(PermissionError):
            run_authorized("lab-principal",SCOPE.tenant,lambda a,b:set(),
                           rows,[],NOW,text_risk_scope=SCOPE)
        with self.assertRaises(ValueError):
            run(rows,[],SCOPE.tenant,ROLES,NOW,text_risk_ledger=[])
        wrong=Snapshot(replace(SCOPE,service="other"),NOW.date()-timedelta(days=1),
                       NOW.date(),{},True)
        with self.assertRaises(PermissionError):
            run(rows,[],SCOPE.tenant,ROLES,NOW,text_risk_scope=SCOPE,snapshot=wrong)

    def test_pipeline_conflict_not_lost(self):
        first=row(1)
        result=run([first,dict(first,text="ماني راضي طلبي ناقص")],[],SCOPE.tenant,
                   ROLES,NOW,text_risk_scope=SCOPE)
        self.assertEqual(result["text_risk_review"]["blocked_reason"],"conflicting_source_ids")

    def weekly(self, mode="spread", *, complete=True, text_mutation=None):
        ledger, rows, scope=example(NOW.date(),mode,complete=complete)
        rows=[dict(r,text="طلبي ما وصل",sentiment="positive",category="spoofed",
                   urgency_score=10,evidence_status="verified") for r in rows]
        if text_mutation:
            rows=text_mutation(rows)
        return review_text_risk(rows,scope,NOW,tenant=scope.tenant,roles=ROLES,
                                ledger_rows=ledger,weekly_end=NOW.date())

    def test_weekly_escalation_reuses_reconciled_exposure(self):
        result=self.weekly()
        weekly=result["weekly"]
        self.assertEqual(weekly["daily_reconciliation"],"passed")
        self.assertEqual(weekly["review_candidates"],["delivery_delay"])
        match=next(x for x in weekly["category_results"] if x["category"]=="delivery_delay")
        self.assertEqual((match["previous_records"],match["current_records"]),(2,8))
        self.assertAlmostEqual(match["previous_rate"],2.86)
        self.assertAlmostEqual(match["current_rate"],11.43)
        self.assertFalse(weekly["auto_alert"])
        self.assertFalse(weekly["statistical_significance_established"])
        print("TEXT_RISK_WEEKLY",json.dumps(match,sort_keys=True))

    def test_weekly_abstentions_retained_in_denominator_reconciliation(self):
        def mutate(rows):
            return [dict(r,text="التوصيل ممتاز") if i>=2 else r for i,r in enumerate(rows)]
        result=self.weekly(text_mutation=mutate)["weekly"]
        self.assertEqual(result["daily_reconciliation"],"passed")
        self.assertEqual(result["uncategorized_records"],8)
        self.assertEqual(result["review_candidates"],[])

    def test_weekly_coverage_volume_and_concentration(self):
        self.assertEqual(self.weekly(complete=False)["weekly"]["blocked_reason"],
                         "incomplete_exposure")
        for mode in ("volume","single_day","single_token"):
            with self.subTest(mode=mode):
                self.assertEqual(self.weekly(mode)["weekly"]["review_candidates"],[])
        self.assertEqual(self.weekly(text_mutation=lambda r:r[:-1])["weekly"]["blocked_reason"],
                         "daily_record_mismatch")

    def test_no_raw_records_or_identifiers_in_route_output(self):
        result=review([row(i) for i in range(5)])
        dump=json.dumps(result,ensure_ascii=False)
        for not_allowed in ("طلبي ما وصل","fixture-0","author-0",SCOPE.tenant):
            self.assertNotIn(not_allowed,dump)


if __name__=="__main__":
    unittest.main()
