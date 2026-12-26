import unittest
from datetime import datetime, timezone, timedelta
from quality_lab.connect_onboarding_scope import build_scope

class OnboardingScopeTests(unittest.TestCase):
    def test_selected_branch_and_revoked_account(self):
        def row(**kw):
            return dict(tenant="demo",synthetic=True,**kw)
        now=datetime(2026,12,26,tzinfo=timezone.utc)
        targets=[row(account_id=k,provider="google",capability="read") for k in ("a","b")]
        result=build_scope([row(id="r")],dict(candidates=[row(id="r1",city_id="r")]),
            [row(id="a",scope="shared",branch_ids=["r1","r2"]),row(id="b",scope="branch",branch_ids=["r2"])],
            targets,[dict(synthetic=True,provider="google",commercial_approved=True,capabilities=["read"])],
            [dict(targets[0],customer_approved=True,revoked=True,capabilities=["read"],expires_at=now+timedelta(days=1))],
            [row(account_id="a",state="connected",last_sync=now)],tenant="demo",roles={"analyst"},as_of=now)
        self.assertEqual(set(result["registry"]["branches"]),{"r1"})
        self.assertEqual(set(result["registry"]["accounts"]),{"a"})
        self.assertEqual(result["snapshot"]["coverage"]["total"],1)
        self.assertEqual(result["snapshot"]["coverage"]["connected"],0)
        self.assertFalse(result["snapshot"]["safety_established"])
