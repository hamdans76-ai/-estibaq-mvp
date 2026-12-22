import unittest
from datetime import datetime, timezone
from quality_lab.core_pipeline import run

class DialectPipelineTests(unittest.TestCase):
    def test_opt_in_scoped_and_no_risk_change(self):
        now=datetime(2026,12,22,7,tzinfo=timezone.utc)
        row=dict(tenant="a",is_test=True,source_type="support",source_id="one",
                 text="انلطعت على المندوب",category="delivery",sentiment="negative",
                 author_token="one",published_at=now.isoformat())
        rows=[row,dict(row,tenant="b",source_id="foreign"),dict(row,is_test=False,source_id="live")]
        baseline=run(rows,[],"a",{"analyst"},now)
        candidate=run(rows,[],"a",{"analyst"},now,dialect_review=True)
        self.assertNotIn("dialect_review",baseline)
        self.assertEqual(candidate["risk"],baseline["risk"])
        self.assertEqual(candidate["intake"],baseline["intake"])
        self.assertEqual(len(candidate["dialect_review"]),1)
        self.assertEqual(candidate["dialect_review"][0]["issue"],"delivery_delay")
        self.assertTrue(candidate["dialect_review"][0]["review_only"])
    def test_opt_in_type(self):
        with self.assertRaises(ValueError):
            run([],[],"a",{"analyst"},datetime.now(timezone.utc),dialect_review="yes")

    def test_v3_explicit_opt_in_isolation_and_risk(self):
        now=datetime(2026,12,22,7,tzinfo=timezone.utc)
        row=dict(tenant="a",is_test=True,source_type="support",source_id="one",
                 text="ما خصم المبلغ مرتين",category="billing",sentiment="neutral",
                 author_token="one",published_at=now.isoformat())
        rows=[row,dict(row,tenant="b",source_id="foreign"),dict(row,is_test=False,source_id="live")]
        baseline=run(rows,[],"a",{"analyst"},now)
        v2=run(rows,[],"a",{"analyst"},now,dialect_review=True)
        v3=run(rows,[],"a",{"analyst"},now,dialect_review=True,dialect_version="v3")
        self.assertEqual(v2["dialect_review"][0]["version"],"saudi_issue_v2")
        self.assertEqual(len(v3["dialect_review"]),1)
        self.assertEqual(v3["dialect_review"][0]["version"],"saudi_issue_v3")
        self.assertIsNone(v3["dialect_review"][0]["issue"])
        self.assertTrue(v3["dialect_review"][0]["review_only"])
        self.assertEqual({k:v for k,v in v3.items() if k!="dialect_review"},baseline)

    def test_v3_requires_opt_in_and_valid_version(self):
        now=datetime.now(timezone.utc)
        for kwargs in (dict(dialect_version="v3"),dict(dialect_review=True,dialect_version="v4")):
            with self.assertRaises(ValueError):
                run([],[],"a",{"analyst"},now,**kwargs)
