import unittest
from datetime import datetime, timezone, timedelta
from quality_lab.connect_coverage import summarize

class ConnectCoverageTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,26,tzinfo=timezone.utc)
    def row(self,channel,state="connected",hours=1):
        return dict(tenant="demo",synthetic=True,channel=channel,state=state,last_sync=self.now-timedelta(hours=hours))
    def run_summary(self,rows):
        return summarize(rows,tenant="demo",roles={"analyst"},as_of=self.now)
    def test_freshness(self):
        r=self.run_summary([self.row("a"),self.row("b",hours=30),self.row("c","revoked")])
        self.assertEqual((r["total"],r["connected"],r["fresh"]),(3,2,1))
    def test_empty(self):
        self.assertIsNone(self.run_summary([])["fresh_fraction"])
    def test_scope(self):
        with self.assertRaises(PermissionError):
            self.run_summary([dict(self.row("a"),tenant="other")])
    def test_duplicate(self):
        with self.assertRaises(ValueError):
            self.run_summary([self.row("a"),self.row("a")])
    def test_future_sync(self):
        with self.assertRaises(ValueError):
            self.run_summary([self.row("a",hours=-1)])

    def test_scoped_risk(self):
        from quality_lab.connect_coverage import scoped_snapshot
        targets=[dict(self.row("google",hours=30),branch="riyadh",account="a"),
                 dict(self.row("google"),branch="arar",account="b")]
        signals=[dict(tenant="demo",synthetic=True,branch="riyadh",account="a",
                      channel="google",id="s1",severity="critical",available_at=self.now)]
        def snap(**kw):
            return scoped_snapshot(targets,signals,tenant="demo",roles={"analyst"},as_of=self.now,**kw)
        r=snap(branch="riyadh")
        self.assertEqual((r["risk"],r["observation"]),("urgent_review","limited"))
        self.assertEqual(r["coverage"]["fresh"],0)
        a=snap(account="b")
        self.assertEqual((a["risk"],a["coverage"]["fresh"]),("no_observed_signal",1))
        self.assertFalse(a["safety_established"])
        self.assertEqual(snap(branch="unknown")["observation"],"limited")
        self.assertEqual(snap()["coverage"]["total"],2)
