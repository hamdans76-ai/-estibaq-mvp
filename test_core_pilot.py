import unittest
from dataclasses import replace
from datetime import date, timedelta

from quality_lab.core_coverage_ledger import DailyEvidence, MetricEvidence, DEFINITIONS
from quality_lab.core_pilot import PilotPlan, SurveyDay, evaluate_pilot
from quality_lab.service_quality import Scope


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.scope = Scope("demo", "delivery", "support")
        self.plan = PilotPlan(self.scope, date(2026, 1, 1), ("standard", "assisted"))
        self.end = self.plan.start + timedelta(days=56)
        self.coverage, self.survey = [], []
        for j in range(56):
            d = self.plan.start + timedelta(days=j)
            # Different transaction mix; the two stratum-specific rates stay fixed.
            a, b = (80,20) if j < 28 else (20,80)
            # Standard: 50% response, 80% favourable.
            # Assisted: 25% response, 20% favourable.
            x = SurveyDay(self.scope,d,"standard",a,a,a//2,a*2//5,"synthetic-a")
            y = SurveyDay(self.scope,d,"assisted",b,b,b//4,b//20,"synthetic-b")
            self.survey.extend((x,y))
            metrics = tuple(MetricEvidence(k,
                          x.favourable+y.favourable if k=="csat" else 80,
                          x.valid+y.valid if k=="csat" else 100,
                          definition,"synthetic-metric") for k,definition in DEFINITIONS.items())
            self.coverage.append(DailyEvidence(self.scope,d,"complete","synthetic-cover",
                                   metrics,100,2,"synthetic-exposure","synthetic-complaints"))

    def report(self, **kw):
        args = dict(plan=self.plan,coverage=self.coverage,survey=self.survey,
                    as_of=self.end,tenant="demo",roles={"analyst"})
        args.update(kw)
        return evaluate_pilot(**args)

    def test_complete_reconciled_exposure_and_mix(self):
        r = self.report()
        self.assertEqual(r["status"],"descriptive_only")
        self.assertEqual(r["before"]["survey"]["eligible"],2800)
        self.assertEqual(r["before"]["survey"]["valid"],1260)
        self.assertEqual(r["after"]["survey"]["valid"],840)
        self.assertEqual(r["response_delta_pp"],-15.0)
        self.assertEqual(r["before"]["response_gap_pp"],25.0)
        self.assertEqual(r["after"]["response_gap_pp"],25.0)
        self.assertLess(r["respondent_favourable_delta_pp"],0)
        self.assertEqual(r["baseline_mix_standardized_delta_pp"],0.0)
        self.assertEqual(r["exposure_comparison"]["before"]["rate_per_1000"],20)
        for flag in ("representativeness_established","causality_established",
                     "human_review_established","auto_alert","approved"):
            self.assertIs(r[flag],False)
        self.assertNotIn("synthetic-a",str(r))
        self.assertNotIn("source_ref",str(r))

    def test_interval_and_nonresponse_bounds(self):
        summary = self.report()["before"]["survey"]
        lo, hi = summary["eligible_favourable_identification_bounds_pct"]
        self.assertEqual((lo,hi),(33.0,88.0))
        p = summary["respondent_favourable_pct"]
        l,h = summary["respondent_wilson95_pct"]
        self.assertLess(l,p)
        self.assertGreater(h,p)

    def test_open_period_not_invented(self):
        r = self.report(coverage=self.coverage[:30],survey=self.survey[:60],
                        as_of=self.plan.start+timedelta(days=30))
        self.assertEqual(r["before"]["status"],"descriptive_only")
        self.assertEqual(r["after"]["status"],"period_not_completed")
        self.assertIsNone(r["response_delta_pp"])

    def test_missing_cell_blocks_comparison_not_coverage_counts(self):
        r = self.report(survey=self.survey[:-1])
        self.assertEqual(r["after"]["missing_survey_cells"],1)
        self.assertIsNone(r["after"]["survey"])
        self.assertIsNone(r["baseline_mix_standardized_delta_pp"])
        self.assertEqual(r["exposure_comparison"]["status"],"descriptive_review_only")

    def test_missing_day_blocks_comparison_and_exposure(self):
        r = self.report(coverage=self.coverage[:-1])
        self.assertEqual(r["after"]["complete_days"],27)
        self.assertIsNone(r["after"]["survey"])
        self.assertEqual(r["exposure_comparison"]["status"],"insufficient_exposure")

    def test_missing_csat_blocks_survey_comparison(self):
        row = self.coverage[-1]
        r = self.report(coverage=self.coverage[:-1]+[replace(row,metrics=row.metrics[1:])])
        self.assertEqual(r["after"]["missing_csat_days"],1)
        self.assertIsNone(r["after"]["survey"])

    def test_transaction_count_mismatch(self):
        with self.assertRaisesRegex(ValueError,"transaction"):
            self.report(coverage=self.coverage[:-1]+[replace(self.coverage[-1],transactions=101)])

    def test_csat_count_mismatch(self):
        row = self.survey[-1]
        with self.assertRaisesRegex(ValueError,"CSAT"):
            self.report(survey=self.survey[:-1]+[replace(row,favourable=row.favourable+1)])

    def test_duplicate_rows_fail_closed(self):
        for kw in (dict(coverage=self.coverage+[self.coverage[0]]),
                   dict(survey=self.survey+[self.survey[0]])):
            with self.subTest(kw=list(kw)), self.assertRaises(ValueError):
                self.report(**kw)

    def test_scope_authorization_and_isolation(self):
        for kw in (dict(tenant="foreign"),dict(roles={"viewer"})):
            with self.assertRaises(PermissionError):
                self.report(**kw)
        alien = Scope("foreign","delivery","support")
        other = Scope("demo","delivery","other")
        for scope in (alien, other):
            self.assertEqual(self.report(coverage=self.coverage+[replace(self.coverage[0],scope=scope)],
                           survey=self.survey+[replace(self.survey[0],scope=scope)]),self.report())

    def test_invalid_survey_metadata(self):
        row = self.survey[0]
        for kw in (dict(synthetic=False),dict(eligible=True),dict(valid=81),
                   dict(favourable=-1),dict(evidence_ref=""),dict(definition="wrong"),
                   dict(stratum="unknown")):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                self.report(survey=[replace(row,**kw)]+self.survey[1:])

    def test_non_synthetic_coverage_and_plan_denied(self):
        with self.assertRaises(ValueError):
            self.report(coverage=[replace(self.coverage[0],synthetic=False)]+self.coverage[1:])
        with self.assertRaises(ValueError):
            self.report(plan=replace(self.plan,synthetic=False))

    def test_future_data_rejected(self):
        with self.assertRaises(ValueError):
            self.report(as_of=self.end-timedelta(days=1))

    def test_no_responses_not_zero_satisfaction(self):
        survey = [replace(r,valid=0,favourable=0) for r in self.survey]
        coverage = [replace(r,metrics=(replace(r.metrics[0],favourable=0,eligible=0),)+r.metrics[1:])
                    for r in self.coverage]
        r = self.report(survey=survey,coverage=coverage)
        self.assertEqual(r["before"]["survey"]["response_pct_of_eligible"],0)
        self.assertIsNone(r["before"]["survey"]["respondent_favourable_pct"])
        self.assertIsNone(r["before"]["survey"]["respondent_wilson95_pct"])
        self.assertEqual(r["before"]["survey"]["eligible_favourable_identification_bounds_pct"],[0,100])
        self.assertIsNone(r["baseline_mix_standardized_delta_pp"])

    def test_zero_transactions_not_known_rate(self):
        survey = [replace(r,eligible=0,invited=0,valid=0,favourable=0) for r in self.survey]
        coverage = [replace(r,transactions=0,complaint_records=0,
                    metrics=(replace(r.metrics[0],favourable=0,eligible=0),)+r.metrics[1:])
                    for r in self.coverage]
        r = self.report(coverage=coverage,survey=survey)
        self.assertIsNone(r["before"]["survey"]["response_pct_of_eligible"])
        self.assertIsNone(r["before"]["survey"]["eligible_favourable_identification_bounds_pct"])
        self.assertEqual(r["exposure_comparison"]["status"],"insufficient_exposure")

    def test_small_stratum_suppresses_standardized_comparison(self):
        survey = [replace(r,valid=0,favourable=0) if r.stratum=="assisted" else r for r in self.survey]
        coverage = []
        for r in self.coverage:
            s = next(s for s in survey if s.day==r.day and s.stratum=="standard")
            coverage.append(replace(r,metrics=(replace(r.metrics[0],favourable=s.favourable,
                                                       eligible=s.valid),)+r.metrics[1:]))
        r = self.report(coverage=coverage,survey=survey)
        self.assertFalse(r["before"]["all_strata_floor_met"])
        self.assertIsNone(r["baseline_mix_standardized_delta_pp"])
        self.assertIsNotNone(r["respondent_favourable_delta_pp"])

    def test_plan_strata_validation(self):
        for strata in (("a","a"),("a",),("a","BAD!"),["a","b"]):
            with self.subTest(strata=strata), self.assertRaises(ValueError):
                self.report(plan=replace(self.plan,strata=strata))


if __name__ == "__main__":
    unittest.main()
