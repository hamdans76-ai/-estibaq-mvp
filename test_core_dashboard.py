import unittest
from test_core_risk import RiskTests
from quality_lab.core_dashboard import dashboard_metrics

class DashboardTests(unittest.TestCase):
    def test_metrics(self):
        fixture=RiskTests(); fixture.setUp()
        r=dashboard_metrics(fixture.rows+[fixture.rows[0]],'a',fixture.now)
        self.assertEqual((r['accepted'],r['duplicates']),(5,1))
        self.assertTrue(r['synthetic'])
        self.assertFalse(r['coverage_confirmed'])
        self.assertEqual(r['patterns'], [('delivery',5,'orange')])
