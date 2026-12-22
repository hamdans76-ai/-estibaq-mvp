import unittest
from dataclasses import replace
from datetime import date,timedelta
from quality_lab.core_alert_review import review_escalation
from quality_lab.core_alert_demo import example,run_example
from quality_lab.service_quality import Scope

class AlertReviewTests(unittest.TestCase):
    def setUp(self):
        self.end=date(2026,12,22)
        self.ledgers,self.rows,self.scope=example(self.end)
    def run_case(self,ledgers=None,rows=None,**kw):
        args=dict(tenant="demo",roles={"analyst"},categories={"delivery_delay"})
        args.update(kw)
        return review_escalation(self.ledgers if ledgers is None else ledgers,
            self.rows if rows is None else rows,self.scope,self.end,self.end,**args)
    def test_distributed_growth(self):
        r=self.run_case(); x=r["category_results"][0]
        self.assertEqual(r["review_candidates"],["delivery_delay"])
        self.assertEqual((x["previous_records"],x["current_records"]),(2,8))
        self.assertEqual((x["previous_rate"],x["current_rate"]),(2.86,11.43))
        self.assertEqual(x["active_days"],4)
        self.assertEqual(x["distinct_author_tokens"],8)
        self.assertFalse(r["auto_alert"]); self.assertFalse(r["auto_escalation"])
    def test_volume_growth_does_not_flag(self):
        r=run_example(self.end,"volume")
        self.assertEqual(r["review_candidates"],[])
        self.assertEqual(r["category_results"][0]["current_rate"],1.9)
    def test_one_token_not_spread(self):
        x=run_example(self.end,"single_token")["category_results"][0]
        self.assertFalse(x["review_candidate"]); self.assertFalse(x["checks"]["distinct_tokens"])
        self.assertFalse(x["checks"]["no_single_token_majority"])
    def test_one_day_not_spread(self):
        x=run_example(self.end,"single_day")["category_results"][0]
        self.assertFalse(x["review_candidate"]); self.assertFalse(x["checks"]["active_days"])
    def test_missing_day_blocks(self):
        r=run_example(self.end,complete=False)
        self.assertEqual(r["blocked_reason"],"incomplete_exposure")
        self.assertEqual(r["category_results"],[])
    def test_zero_exposure_blocks(self):
        r=self.run_case(ledgers=[replace(x,transactions=0) for x in self.ledgers])
        self.assertEqual(r["blocked_reason"],"incomplete_exposure")
    def test_small_exposure_blocks(self):
        r=self.run_case(ledgers=[replace(x,transactions=10) for x in self.ledgers])
        self.assertEqual(r["blocked_reason"],"small_exposure")
    def test_missing_daily_record(self):
        self.assertEqual(self.run_case(rows=self.rows[:-1])["blocked_reason"],"daily_record_mismatch")
    def test_equal_totals_wrong_days(self):
        l=list(self.ledgers)
        l[7]=replace(l[7],complaint_records=1)
        l[8]=replace(l[8],complaint_records=1)
        self.assertEqual(self.run_case(ledgers=l)["blocked_reason"],"daily_record_mismatch")
    def test_duplicate_not_counted(self):
        r=self.run_case(rows=self.rows+[dict(self.rows[-1])])
        self.assertEqual(r["exact_duplicates"],1); self.assertTrue(r["review_candidates"])
    def test_conflicting_id_blocked(self):
        r=self.run_case(rows=self.rows+[dict(self.rows[-1],author_token="other")])
        self.assertEqual(r["blocked_reason"],"conflicting_source_ids")
    def test_foreign_and_live_excluded(self):
        row=self.rows[-1]
        extras=[dict(row,tenant="other",scope=Scope("other","delivery","support"),published_at="bad"),
                dict(row,is_test=False,published_at="bad"),
                dict(row,scope=Scope("demo","billing","support"),published_at="bad"),
                dict(row,source_type="portal",published_at="bad")]
        self.assertEqual(self.run_case(rows=self.rows+extras),self.run_case())
    def test_wrong_permissions_fail_first(self):
        def poison():
            raise RuntimeError("must not consume")
            yield None
        with self.assertRaises(PermissionError): self.run_case(ledgers=poison(),tenant="other")
        with self.assertRaises(PermissionError): self.run_case(ledgers=poison(),roles={"viewer"})
    def test_unknown_author_no_escalation(self):
        r=self.run_case(rows=self.rows[:-1]+[dict(self.rows[-1],author_token=None)])
        x=r["category_results"][0]
        self.assertFalse(x["review_candidate"]); self.assertEqual(x["unknown_author_records"],1)
    def test_uncategorized_counts_but_not_inferred(self):
        r=self.run_case(rows=self.rows[:-1]+[dict(self.rows[-1],category=None)])
        self.assertEqual(r["uncategorized_records"],1)
        self.assertEqual(r["category_results"][0]["current_records"],7)
    def test_bad_category_and_invalid_timestamp(self):
        for invalid in (dict(category="other"),dict(published_at="2026-12-20"),dict(source_id=""),dict(author_token=" ")):
            with self.assertRaises(ValueError):
                self.run_case(rows=self.rows[:-1]+[dict(self.rows[-1],**invalid)])
    def test_utc_boundary_and_no_future(self):
        row=self.rows[-1]
        future=dict(row,source_id="future",published_at=self.end.isoformat()+"T00:00:00+00:00")
        self.assertEqual(self.run_case(rows=self.rows+[future]),self.run_case())
    def test_zero_prior_rate_not_infinity(self):
        l=[replace(r,complaint_records=0) if i<7 else r for i,r in enumerate(self.ledgers)]
        r=self.run_case(ledgers=l,rows=self.rows[2:])
        self.assertEqual(r["category_results"][0]["previous_rate"],0)
        self.assertTrue(r["review_candidates"])
    def test_claimed_severity_does_not_change_result(self):
        r=self.run_case(rows=[dict(x,urgency_score=10,evidence_status="verified",sentiment="negative") for x in self.rows])
        self.assertEqual(r,self.run_case())

if __name__=="__main__":
    unittest.main()
