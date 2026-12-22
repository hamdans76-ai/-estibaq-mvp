import unittest
from dataclasses import replace
from datetime import date, timedelta
from quality_lab.service_quality import Scope, WEIGHTS, compare
from quality_lab.core_coverage_ledger import summarize, DEFINITIONS
from quality_lab.core_coverage_demo import fixture, scenario

class CoverageLedgerTests(unittest.TestCase):
    def setUp(self):
        self.scope=Scope("demo","delivery","support")
        self.end=date(2026,12,22)
        self.start=self.end-timedelta(days=7)
        self.counts={k:(80,100) for k in WEIGHTS}
        self.rows=fixture(self.scope,self.start,self.end,self.counts,complete=True,transactions=1000,complaints=8)

    def report(self,rows=None,**changes):
        kw=dict(scope=self.scope,start=self.start,end=self.end,as_of=self.end,tenant="demo",roles={"analyst"})
        kw.update(changes)
        return summarize(self.rows if rows is None else rows,**kw)

    def test_full_period_sums_and_exposure(self):
        r=self.report()
        self.assertEqual(r["snapshot"].counts,self.counts)
        self.assertEqual(r["quality"]["score"],80.0)
        self.assertEqual(r["complete_days"],7)
        self.assertEqual(r["transactions"],1000)
        self.assertEqual(r["complaint_records_per_1000"],8.0)

    def test_missing_day_blocks_score_and_rate(self):
        r=self.report(self.rows[:-1])
        self.assertEqual(r["complete_days"],6)
        self.assertEqual(r["missing_days"],((self.end-timedelta(days=1)).isoformat(),))
        self.assertIsNone(r["quality"]["score"])
        self.assertIsNone(r["transactions"])
        self.assertIsNone(r["complaint_records_per_1000"])

    def test_partial_day_not_zero_or_complete(self):
        r=self.report(self.rows[:-1]+[replace(self.rows[-1],status="partial")])
        self.assertEqual(r["incomplete_days"],((self.end-timedelta(days=1)).isoformat(),))
        self.assertIsNone(r["quality"]["score"])
        self.assertIsNone(r["complaint_records_per_1000"])

    def test_missing_dimension_blocks_esqi_not_exposure(self):
        r=self.report(self.rows[:-1]+[replace(self.rows[-1],metrics=self.rows[-1].metrics[:-1])])
        self.assertEqual(r["metric_days"]["easy_service"],6)
        self.assertIsNone(r["quality"]["score"])
        self.assertEqual(r["complaint_records_per_1000"],8.0)

    def test_missing_exposure_does_not_invent_rate(self):
        r=self.report(self.rows[:-1]+[replace(self.rows[-1],transactions=None,transaction_ref=None)])
        self.assertEqual(r["quality"]["score"],80.0)
        self.assertFalse(r["exposure_complete"])
        self.assertIsNone(r["complaint_records_per_1000"])

    def test_zero_exposure_distinct_from_missing(self):
        rows=[replace(r,transactions=0,complaint_records=0) for r in self.rows]
        result=self.report(rows)
        self.assertEqual(result["transactions"],0)
        self.assertTrue(result["exposure_complete"])
        self.assertIsNone(result["complaint_records_per_1000"])

    def test_scope_exclusion_and_access(self):
        foreign=replace(self.rows[0],scope=Scope("foreign","delivery","support"),transactions=99999)
        wrong_service=replace(self.rows[0],scope=Scope("demo","appointment","support"))
        self.assertEqual(self.report(self.rows+[foreign,wrong_service])["transactions"],1000)
        for kw in (dict(tenant="foreign"),dict(roles={"viewer"})):
            with self.assertRaises(PermissionError): self.report(**kw)

    def test_live_rejected_and_duplicates_rejected(self):
        with self.assertRaises(ValueError): self.report([replace(self.rows[0],synthetic=False)])
        with self.assertRaises(ValueError): self.report(self.rows+[self.rows[0]])

    def test_wrong_definition_and_inconsistent_count(self):
        row=self.rows[0]
        for item in (replace(row.metrics[0],definition="wrong"),replace(row.metrics[0],favourable=999),
                     replace(row.metrics[0],source_ref=""),replace(row.metrics[0],eligible=True)):
            with self.assertRaises(ValueError): self.report([replace(row,metrics=(item,)+row.metrics[1:])])

    def test_evidence_required(self):
        for row in (replace(self.rows[0],coverage_ref=""),replace(self.rows[0],transaction_ref=None),
                    replace(self.rows[0],complaint_records=-1)):
            with self.assertRaises(ValueError): self.report([row])

    def test_date_gates_and_small_sample(self):
        for kw in (dict(as_of=self.end-timedelta(days=1)),dict(start=self.end),dict(start=self.end-timedelta(days=367))):
            with self.assertRaises(ValueError): self.report(**kw)
        small=fixture(self.scope,self.start,self.end,{k:(1,2) for k in WEIGHTS},complete=True,transactions=10,complaints=1)
        self.assertIsNone(self.report(small)["quality"]["score"])

    def test_sector_scenario_and_improvement(self):
        before,after,public=scenario(self.end,complete=True)
        self.assertEqual(after["quality"]["score"],83.75)
        self.assertEqual(public["quality"]["score"],87.9)
        self.assertEqual(after["complaint_records_per_1000"],8.0)
        self.assertEqual(public["complaint_records_per_1000"],10.0)
        self.assertEqual(compare(before["snapshot"],after["snapshot"])["delta"],2.0)
        with self.assertRaises(ValueError): compare(after["snapshot"],public["snapshot"])
        self.assertIsNone(scenario(self.end,complete=False)[1]["quality"]["score"])

if __name__=="__main__": unittest.main()
