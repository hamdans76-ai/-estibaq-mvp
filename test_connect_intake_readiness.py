import unittest
from quality_lab.connect_intake_readiness import readiness

class IntakeReadinessTests(unittest.TestCase):
    def test_readiness(self):
        registry=dict(tenant="demo",branches={"b":{"name":"العليا"}},accounts={"a":{}})
        def check(total,connected,fresh):
            return readiness(registry,dict(total=total,connected=connected,fresh=fresh),tenant="demo",roles={"analyst"})
        self.assertEqual(check(1,1,1)["status"],"lab_ready")
        self.assertFalse(check(1,1,1)["decision_authorized"])
        self.assertIn("incomplete_connection",check(1,0,0)["issues"])
        self.assertIn("stale_connection",check(1,1,0)["issues"])
        with self.assertRaises(ValueError):
            check(1,0,1)
        with self.assertRaises(ValueError):
            check(2,2,2)
        with self.assertRaises(PermissionError):
            readiness(registry,{},tenant="other",roles={"analyst"})
