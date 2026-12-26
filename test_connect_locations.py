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
