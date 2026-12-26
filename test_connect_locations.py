import unittest
from quality_lab.connect_locations import build_registry, attribute

class LocationTests(unittest.TestCase):
    def row(self,**kw):
        return dict(tenant="demo",synthetic=True,**kw)
    def registry(self):
        return build_registry([self.row(id="r"),self.row(id="j")],
            [self.row(id="r1",city_id="r"),self.row(id="r2",city_id="r"),self.row(id="j1",city_id="j")],
            [self.row(id="central",scope="organization"),self.row(id="shared",scope="shared",branch_ids=["r1","r2"]),
             self.row(id="city",scope="city",city_id="r")],tenant="demo",roles={"analyst"})
    def attr(self,rows):
        return attribute(self.registry(),rows,tenant="demo",roles={"analyst"})
    def test_shared_no_fanout(self):
        r=self.attr([self.row(account_id="shared",source_id="1")])
        self.assertEqual(len(r),1)
        self.assertIsNone(r[0]["branch_id"])
    def test_verified_branch(self):
        r=self.attr([self.row(account_id="shared",source_id="1",verified_branch_id="r2")])
        self.assertEqual((r[0]["city_id"],r[0]["branch_id"]),("r","r2"))
    def test_outside_scope(self):
        with self.assertRaises(ValueError):
            self.attr([self.row(account_id="shared",source_id="1",verified_branch_id="j1")])
    def test_city_only(self):
        r=self.attr([self.row(account_id="city",source_id="1")])
        self.assertEqual(r[0]["city_id"],"r")
        self.assertIsNone(r[0]["branch_id"])
    def test_duplicate(self):
        s=self.row(account_id="central",source_id="1")
        with self.assertRaises(ValueError):
            self.attr([s,s])

    def test_snapshot(self):
        from datetime import datetime, timezone
        from quality_lab.connect_location_snapshot import snapshot
        now=datetime(2026,12,26,tzinfo=timezone.utc)
        connections=[self.row(account_id="shared",state="connected",last_sync=now)]
        signals=[self.row(account_id="shared",source_id="1",severity="critical",available_at=now)]
        def snap(**kw):
            return snapshot(self.registry(),connections,signals,tenant="demo",roles={"analyst"},as_of=now,**kw)
        self.assertEqual(snap()["coverage"]["total"],3)
        self.assertEqual(len(snap()["evidence"]),1)
        self.assertEqual(snap()["risk"],"urgent_review")
        r=snap(branch="r1")
        self.assertEqual(r["coverage"]["fresh"],1)
        self.assertEqual(r["evidence"],[])
        self.assertEqual(len(r["unassigned_context"]),1)
        self.assertFalse(r["safety_established"])
        self.assertEqual(snap(city="j")["coverage"]["total"],1)
