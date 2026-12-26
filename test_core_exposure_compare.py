import unittest
from dataclasses import replace
from datetime import date,timedelta
from quality_lab.core_coverage_demo import scenario,volume_scenario
from quality_lab.core_exposure_compare import compare_exposure
from quality_lab.service_quality import Scope


def compare(a,b,**kw):
    return compare_exposure(a,b,tenant=kw.get("tenant","demo"),roles=kw.get("roles",{"analyst"}))


def counts(a,n,c):
    return dict(a,transactions=n,complaint_records=c,complaint_records_per_1000=round(1000*c/n,2) if n else None)


class ExposureCompareTests(unittest.TestCase):
    def setUp(self):
        self.day=date(2026,12,22)
        self.before,self.after,self.gov=scenario(self.day,complete=True)

    def test_equal_volume(self):
        r=compare(self.before,self.after)
        self.assertEqual(r["rate_delta_per_1000"],-4)
        self.assertEqual(r["relative_rate_change_pct"],-33.33)
        self.assertFalse(r["direction_conflict"])
        self.assertFalse(r["auto_alert"])

    def test_volume_reversal(self):
        r=compare(*volume_scenario(self.day,complete=True))
        self.assertEqual(r["count_direction"],"increase")
        self.assertEqual(r["rate_direction"],"decrease")
        self.assertEqual(r["volume_direction"],"increase")
        self.assertTrue(r["direction_conflict"])
        self.assertEqual(r["after"]["rate_per_1000"],8)
        self.assertFalse(r["statistical_significance_established"])

    def test_missing_days_block(self):
        a,b,_=scenario(self.day,complete=False)
        r=compare(a,b)
        self.assertEqual(r["status"],"insufficient_exposure")
        self.assertIsNone(r["rate_delta_per_1000"])
        self.assertIsNone(r["before"])

    def test_missing_exposure_blocks(self):
        r=compare(self.before,dict(self.after,exposure_complete=False))
        self.assertIsNone(r["rate_direction"])

    def test_zero_denominator(self):
        self.assertEqual(compare(self.before,counts(self.after,0,0))["status"],"insufficient_exposure")

    def test_zero_previous_complaints(self):
        r=compare(counts(self.before,1000,0),self.after)
        self.assertEqual(r["rate_delta_per_1000"],8)
        self.assertIsNone(r["relative_rate_change_pct"])

    def test_equal_rate_different_count(self):
        r=compare(self.before,counts(self.after,2000,24))
        self.assertEqual(r["rate_direction"],"unchanged")
        self.assertTrue(r["direction_conflict"])

    def test_rounding_does_not_hide_direction(self):
        r=compare(counts(self.before,1_000_000,1),counts(self.after,1_000_000,2))
        self.assertEqual(r["before"]["rate_per_1000"],r["after"]["rate_per_1000"])
        self.assertEqual(r["rate_direction"],"increase")

    def test_scope_roles_and_services(self):
        with self.assertRaises(PermissionError):
            compare(self.before,self.after,tenant="other")
        with self.assertRaises(PermissionError):
            compare(self.before,self.after,roles={"viewer"})
        with self.assertRaises(ValueError):
            compare(self.before,self.gov)
        other=dict(self.after,snapshot=replace(self.after["snapshot"],scope=Scope("other","delivery","support")))
        with self.assertRaises(PermissionError):
            compare(self.before,other)

    def test_period_not_comparable(self):
        for delta in (1,-1):
            s=self.after["snapshot"]
            after=dict(self.after,snapshot=replace(s,start=s.start+timedelta(days=delta),end=s.end+timedelta(days=delta)))
            with self.assertRaises(ValueError):
                compare(self.before,after)
        s=self.after["snapshot"]
        with self.assertRaises(ValueError):
            compare(self.before,dict(self.after,snapshot=replace(s,end=s.end+timedelta(days=1))))

    def test_live_and_definition_rejected(self):
        for extra in (dict(synthetic=False),dict(definition="other")):
            with self.assertRaises(ValueError):
                compare(self.before,dict(self.after,**extra))

    def test_inconsistent_summary_rejected(self):
        for extra in (dict(complete_days=6),dict(transactions=True),dict(complaint_records=-1),
                      dict(complaint_records_per_1000=999),dict(missing_days=("2026-12-20",))):
            with self.assertRaises(ValueError):
                compare(self.before,dict(self.after,**extra))
        after=dict(self.after,snapshot=replace(self.after["snapshot"],coverage_confirmed=False))
        with self.assertRaises(ValueError):
            compare(self.before,after)


    def test_adaptive_evidence_validated_scope(self):
        from quality_lab.core_exposure_compare import compare_adaptive_evidence
        r=compare_adaptive_evidence(self.before,self.after,tenant="demo",roles={"analyst"})
        self.assertIsNotNone(r["evidence"]["increase_p"])
        self.assertFalse(r["auto_alert"])
        with self.assertRaises(PermissionError):
            compare_adaptive_evidence(self.before,self.after,tenant="other",roles={"analyst"})

    def test_adaptive_evidence_missing_coverage(self):
        from quality_lab.core_exposure_compare import compare_adaptive_evidence
        a,b,_=scenario(self.day,complete=False)
        r=compare_adaptive_evidence(a,b,tenant="demo",roles={"analyst"})
        self.assertIsNone(r["evidence"])


if __name__=="__main__":
    unittest.main()
