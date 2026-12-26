import unittest
from quality_lab.connect_shared_selection import selection,matches_history

class SharedSelectionTests(unittest.TestCase):
    def test_scope(self):
        registry=dict(tenant="demo",cities={"r":{},"j":{}},branches={"r1":{"city_id":"r"},"j1":{"city_id":"j"}},accounts={"g":{"scope":"branch","branch_ids":["r1"]}})
        def choose(**kw):
            return selection(registry,tenant="demo",roles={"analyst"},**kw)
        s=choose(branch="r1",account="g")
        self.assertEqual(s["city"],"r")
        record=dict(tenant="demo",synthetic=True,city_id="r",branch_id="r1",account_id="g")
        self.assertTrue(matches_history(record,s))
        self.assertFalse(matches_history(dict(record,branch_id="j1"),s))
        with self.assertRaises(ValueError):
            choose(branch="j1",account="g")
        with self.assertRaises(ValueError):
            choose(city="j",branch="r1")
        with self.assertRaises(PermissionError):
            matches_history(dict(record,tenant="other"),s)
