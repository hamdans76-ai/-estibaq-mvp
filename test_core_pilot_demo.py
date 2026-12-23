import unittest
from quality_lab.core_pilot_demo import SECTORS, SCENARIOS, FIELD_GATES, fixture, scenario
from quality_lab.core_pilot_preview import pct, pp, interval, render


class FakeStreamlit:
    """Record output only; does not simulate browser behavior."""
    def __init__(self, sector, state):
        self.selections = iter((SECTORS[sector][0], SCENARIOS[state]))
        self.messages = []
    def selectbox(self, label, options, **kw):
        value=next(self.selections)
        assert value in options
        return value
    def __getattr__(self, name):
        if name=="expander":
            from contextlib import nullcontext
            return lambda *args, **kw: nullcontext()
        return lambda *args, **kw: self.messages.extend(str(a) for a in args)


class PilotDemoTests(unittest.TestCase):
    def test_sectors_have_distinct_scopes(self):
        retail=fixture("retail")[0].scope
        government=fixture("government")[0].scope
        self.assertNotEqual(retail.tenant,government.tenant)
        self.assertNotEqual(retail.service,government.service)
        self.assertNotEqual(retail.channel,government.channel)

    def test_complete_two_sectors(self):
        for sector in SECTORS:
            with self.subTest(sector=sector):
                r=scenario(sector,"complete")["report"]
                self.assertEqual(r["before"]["survey"]["valid"],1260)
                self.assertEqual(r["after"]["survey"]["valid"],840)
                self.assertEqual(r["baseline_mix_standardized_delta_pp"],0)
                self.assertFalse(r["approved"])

    def test_missing_cases_keep_independent_exposure_distinct(self):
        for sector in SECTORS:
            for state,n in (("missing_coverage",27),("missing_survey",28)):
                r=scenario(sector,state)["report"]
                self.assertEqual(r["after"]["complete_days"],n)
                self.assertIsNone(r["after"]["survey"])
                self.assertIsNone(r["response_delta_pp"])
                self.assertEqual(r["exposure_comparison"]["status"],
                                 "insufficient_exposure" if n==27 else "descriptive_review_only")

    def test_open_period(self):
        r=scenario("government","open_period")["report"]
        self.assertEqual(r["after"]["status"],"period_not_completed")
        self.assertIsNone(r["after"]["survey"])
        self.assertIsNone(r["exposure_comparison"])

    def test_zero_response_is_not_zero_satisfaction(self):
        r=scenario("retail","zero_response")["report"]
        self.assertEqual(r["after"]["survey"]["response_pct_of_eligible"],0.0)
        self.assertIsNone(r["after"]["survey"]["respondent_favourable_pct"])
        self.assertIsNone(r["respondent_favourable_delta_pp"])

    def test_blocked_returns_no_aggregate(self):
        for sector in SECTORS:
            for state in ("denied","inconsistent"):
                self.assertEqual(scenario(sector,state),{"status":state,"report":None})

    def test_unrecognized_scenario_rejected(self):
        for sector,state in (("live","complete"),("retail","upload")):
            with self.assertRaises(ValueError):
                scenario(sector,state)

    def test_format_unavailable_distinct_from_zero(self):
        self.assertEqual(pct(None),"غير متاح")
        self.assertEqual(pct(0),"0.00%")
        self.assertEqual(pp(0),"0.00 نقطة مئوية")
        self.assertEqual(interval(None),"غير متاح")

    def test_render_states(self):
        for sector in SECTORS:
            for state in SCENARIOS:
                with self.subTest(sector=sector,state=state):
                    s=FakeStreamlit(sector,state)
                    render(s)
                    self.assertIn("الجاهزية الميدانية والاعتماد النهائي غير معتمدين",s.messages)
                    for label,status in FIELD_GATES:
                        self.assertIn(f"{label}: {status}",s.messages)
                    if state in {"denied","inconsistent"}:
                        self.assertNotIn("الفترة الأولى",s.messages)
                        self.assertNotIn("مقارنة الفترتين",s.messages)
                    if state in {"missing_coverage","missing_survey","open_period"}:
                        self.assertIn("المقارنة النهائية غير متاحة",s.messages)
                    if state=="zero_response":
                        self.assertIn("الرضا لدى المستجيبين: غير متاح",s.messages)
                        self.assertIn("الاستجابة من المؤهلين: 0.00%",s.messages)
                    if state=="complete":
                        self.assertIn("التغير بعد تثبيت مزيج المعاملات: 0.00 نقطة مئوية",s.messages)
                    self.assertFalse(any("synthetic-a" in msg for msg in s.messages))


if __name__ == "__main__":
    unittest.main()
