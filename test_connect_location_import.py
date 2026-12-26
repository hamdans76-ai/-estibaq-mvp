import unittest
from quality_lab.connect_location_import import stage,review

class ImportTests(unittest.TestCase):
    def setUp(self):
        self.row=dict(tenant="demo",synthetic=True,provider="google",account_id="a",location_id="1",name="العليا",city_id="r")
        self.staged=stage([self.row,dict(self.row,location_id="2")],tenant="demo",roles={"analyst"})
        self.key=("google","a","1")
    def test_review(self):
        r=review(self.staged,{self.key:dict(accept=True,branch_id="r1",city_id="r")},tenant="demo",roles={"owner"},cities={"r"})
        self.assertEqual(len(r["candidates"]),1)
        self.assertEqual(r["pending"],1)
        self.assertFalse(r["registry_written"])
    def test_owner(self):
        with self.assertRaises(PermissionError):
            review(self.staged,{},tenant="demo",roles={"analyst"},cities={"r"})
    def test_duplicate(self):
        with self.assertRaises(ValueError):
            stage([self.row,self.row],tenant="demo",roles={"analyst"})
    def test_foreign(self):
        with self.assertRaises(PermissionError):
            stage([dict(self.row,tenant="other")],tenant="demo",roles={"analyst"})

    def test_reconcile(self):
        from quality_lab.connect_location_import import reconcile
        existing=[dict(tenant="demo",synthetic=True,id="r1",source_key=self.key)]
        result=reconcile(self.staged,existing,tenant="demo",roles={"owner"})
        self.assertEqual([x["state"] for x in result["matches"]],["existing_review","new_review"])
        self.assertFalse(result["registry_written"])
        with self.assertRaises(ValueError):
            reconcile(self.staged,existing+[dict(existing[0],id="r2")],tenant="demo",roles={"owner"})
