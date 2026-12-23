"""Functional concurrency assertions; no fragile latency thresholds."""
import unittest

from quality_lab.core_multitenant_load import (
    independent_journals, journal_contention, pipeline_load,
)


class MultiTenantLoadTests(unittest.TestCase):
    def test_concurrent_mixed_corpus_and_audit(self):
        r=pipeline_load(4,40,2,4)
        self.assertEqual((r["completed"],r["expected_denials"]),(8,16))
        self.assertEqual(r["verified_audit_events"],24)
        self.assertEqual(r["peak_inflight"],4)
        self.assertEqual(r["unexpected_outcomes"],0)
        self.assertTrue(r["mock_encoder"])
        self.assertFalse(r["production_capacity_established"])

    def test_sequential_and_concurrent_outcomes_match(self):
        a=pipeline_load(3,32,1,1)
        b=pipeline_load(3,32,1,3)
        for field in ("completed","expected_denials","mixed_input_rows",
                      "verified_audit_events","unexpected_outcomes"):
            self.assertEqual(a[field],b[field])
        self.assertEqual(a["peak_inflight"],1)
        self.assertEqual(b["peak_inflight"],3)

    def test_many_distinct_scopes(self):
        r=pipeline_load(16,32,1,8)
        self.assertEqual(r["completed"],16)
        self.assertEqual(r["expected_denials"],64)
        self.assertEqual(r["verified_audit_events"],80)

    def test_shared_checkpoint_contention_denies_before_read(self):
        r=journal_contention(8)
        self.assertEqual(r["completed"],1)
        self.assertEqual(r["stale_checkpoint_rejections"],7)
        self.assertEqual(r["provider_reads"],1)
        self.assertEqual(r["journal_events"],4)
        self.assertFalse(r["automatic_retry"])

    def test_independent_journals_parallel_and_verified(self):
        r=independent_journals(4,3)
        self.assertEqual(r["completed"],12)
        self.assertEqual(r["expected_denials"],4)
        self.assertEqual(r["foreign_provider_rejections"],4)
        self.assertEqual(r["verified_journals"],4)
        self.assertEqual(r["journal_events"],60)

    def test_workload_bounds(self):
        for params in ((1,32,1,1),(17,32,1,1),(2,31,1,1),(2,501,1,1),
                       (2,32,0,1),(2,32,1,17),(2,32,1,11)):
            with self.subTest(params=params),self.assertRaises(ValueError):
                pipeline_load(*params)
        with self.assertRaises(ValueError):
            journal_contention(17)
        with self.assertRaises(ValueError):
            independent_journals(2,0)


if __name__=="__main__":
    unittest.main()
