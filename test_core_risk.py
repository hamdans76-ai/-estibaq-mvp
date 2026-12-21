import unittest
from datetime import datetime, timezone
from quality_lab.core_risk import assess

class RiskTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026,12,21,tzinfo=timezone.utc)
        self.rows = [dict(tenant='a',is_test=True,source_type='support',source_id=str(i),author_token=str(i),category='delivery',sentiment='negative',published_at=self.now.isoformat()) for i in range(5)]
    def test_threshold(self):
        self.assertEqual(assess(self.rows,'a',self.now)['patterns'], [('delivery',5,'orange')])
    def test_duplicates(self):
        self.assertEqual(assess([self.rows[0]]*5,'a',self.now)['patterns'], [])
    def test_scope(self):
        self.assertEqual(assess([dict(r,tenant='b') for r in self.rows],'a',self.now)['patterns'], [])
    def test_coverage(self):
        self.assertEqual(assess(self.rows,'a',self.now)['historical'], [])
    def test_conflict(self):
        r=assess(self.rows[:3]+[dict(self.rows[0],sentiment='positive')],'a',self.now)
        self.assertEqual((r['patterns'],r['conflicts']),([],1))
