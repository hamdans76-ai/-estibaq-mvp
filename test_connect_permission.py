import unittest
from datetime import datetime,timezone,timedelta
from quality_lab.connect_permission import readiness

class PermissionTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,26,tzinfo=timezone.utc)
        self.target=dict(tenant="demo",synthetic=True,provider="tiktok",account_id="a",capability="comments")
        self.provider=dict(synthetic=True,provider="tiktok",commercial_approved=True,capabilities=["comments"])
        self.grant=dict(self.target,customer_approved=True,capabilities=["comments"],expires_at=self.now+timedelta(days=1))
    def check(self):
        return readiness(self.target,self.provider,self.grant,tenant="demo",roles={"analyst"},as_of=self.now)
    def test_ready_offline(self):
        r=self.check()
        self.assertEqual(r["state"],"lab_ready")
        self.assertFalse(r["network_allowed"])
    def test_provider_pending(self):
        self.provider["commercial_approved"]=False
        self.assertEqual(self.check()["state"],"provider_pending")
    def test_revoked(self):
        self.grant["revoked"]=True
        self.assertEqual(self.check()["state"],"revoked")
    def test_expired(self):
        self.grant["expires_at"]=self.now
        self.assertEqual(self.check()["state"],"expired")
    def test_scope_missing(self):
        self.grant["capabilities"]=["profile"]
        self.assertEqual(self.check()["state"],"scope_missing")
    def test_tenant(self):
        self.grant["tenant"]="other"
        with self.assertRaises(PermissionError):
            self.check()

    def test_permission_coverage(self):
        from quality_lab.connect_permission_coverage import evaluate
        connection=dict(tenant="demo",synthetic=True,account_id="a",state="connected",last_sync=self.now)
        def run(grants):
            return evaluate([self.target],[self.provider],grants,[connection],tenant="demo",roles={"analyst"},as_of=self.now)
        self.assertEqual(run([self.grant])["coverage"]["fresh"],1)
        self.assertEqual(run([])["coverage"]["fresh"],0)
        self.grant["revoked"]=True
        result=run([self.grant])
        self.assertEqual(result["coverage"]["connected"],0)
        self.assertEqual(result["coverage"]["details"][0]["state"],"revoked")
        self.assertEqual(result["coverage"]["total"],1)
