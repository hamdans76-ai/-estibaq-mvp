import unittest
from quality_lab.connect_org_profile import profile,reconcile_count

class OrgProfileTests(unittest.TestCase):
    def test_profile(self):
        def make(name="  منشأة   تجريبية ",country="SA",sector="food",count=2):
            return profile(name,country,sector,count,tenant="demo",roles={"owner"})
        p=make()
        self.assertEqual(p["name"],"منشأة تجريبية")
        self.assertFalse(p["identity_verified"])
        self.assertFalse(reconcile_count(p,dict(tenant="demo",branches={"a":{}}))["match"])
        self.assertTrue(reconcile_count(p,dict(tenant="demo",branches={"a":{},"b":{}}))["match"])
        for kw in (dict(name=" "),dict(name="a\u202eb"),dict(country="XX"),dict(sector="bad"),dict(count=True),dict(count=0)):
            with self.assertRaises(ValueError):
                make(**kw)
        with self.assertRaises(PermissionError):
            reconcile_count(p,dict(tenant="other",branches={}))
