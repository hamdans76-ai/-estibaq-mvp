import tempfile
import unittest
from pathlib import Path
from quality_lab.connect_risk_memory import RiskMemory

class RiskMemoryTests(unittest.TestCase):
    def test_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            path=str(Path(d)/"risk.sqlite")
            store=RiskMemory(path,b"x"*32,"demo")
            empty=(0,"0"*64)
            event=dict(tenant="demo",synthetic=True,incident_id="i1",account_id="a",
                       evidence_id="e1",branch_id="b",city_id="c",severity="critical")
            cp=store.record(event,empty,roles={"analyst"})
            reopened=RiskMemory(path,b"x"*32,"demo")
            rows=reopened.history(cp,roles={"analyst"},active_accounts=set(),active_branches=set())
            self.assertEqual(rows[0]["state"],"open")
            self.assertFalse(rows[0]["source_active"])
            self.assertFalse(rows[0]["branch_active"])
            with self.assertRaises(ValueError):
                reopened.history(empty,roles={"analyst"},active_accounts=set(),active_branches=set())
            with self.assertRaises(PermissionError):
                RiskMemory(path,b"x"*32,"other").history(cp,roles={"analyst"},active_accounts=set(),active_branches=set())
