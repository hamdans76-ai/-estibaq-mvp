import unittest
from datetime import datetime,timezone
from quality_lab.core_pipeline import run

class ResolutionPipelineTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,22,tzinfo=timezone.utc)
        self.row=dict(tenant="a",is_test=True,source_type="support",source_id="one",
                      text="المندوب تأخر، أبي أعرف موعد طلبي",category="delivery",sentiment="negative",
                      author_token="one",published_at=self.now.isoformat())
    def test_explicit_scoped_opt_in_no_changes_to_risk_or_agents(self):
        rows=[self.row,self.row,dict(self.row,tenant="b",source_id="foreign"),
              dict(self.row,is_test=False,source_id="live")]
        baseline=run(rows,[],"a",{"analyst"},self.now)
        result=run(rows,[],"a",{"analyst"},self.now,resolution_review=True)
        self.assertNotIn("resolution_review",baseline)
        self.assertEqual({k:v for k,v in result.items() if k!="resolution_review"},baseline)
        self.assertEqual(len(result["resolution_review"]),1)
        self.assertEqual(result["resolution_review"][0]["requested_action"],"delivery_status_request")
        self.assertFalse(result["resolution_review"][0]["proposal"]["execution"])

    def test_conflicting_source_ids_not_reviewed(self):
        result=run([self.row,dict(self.row,text="أبي استرجاع المبلغ")],[],"a",{"analyst"},self.now,resolution_review=True)
        self.assertEqual(result["resolution_review"],[])

    def test_invalid_scope_or_flag(self):
        with self.assertRaises(PermissionError):
            run([self.row],[],"a",{"viewer"},self.now,resolution_review=True)
        with self.assertRaises(ValueError):
            run([self.row],[],"a",{"analyst"},self.now,resolution_review="yes")

if __name__=="__main__": unittest.main()
