import unittest
from datetime import datetime, timezone, timedelta
from qeu_monitoring import patterns

class TestPatterns(unittest.TestCase):
    def test_thresholds(self):
        now = datetime.now(timezone.utc)
        rows = [dict(category="delivery", sentiment="negative", author_token=str(i), published_at=now.isoformat()) for i in range(5)]
        self.assertEqual(patterns(rows[:2], now), [])
        self.assertEqual(patterns(rows[:3], now), [("delivery", 3, "yellow")])
        self.assertEqual(patterns(rows, now), [("delivery", 5, "orange")])
        self.assertEqual(patterns([rows[0]]*5, now), [])
        self.assertEqual(patterns([dict(r, author_token=None) for r in rows], now), [])
        self.assertEqual(patterns([dict(r, published_at=(now-timedelta(hours=25)).isoformat()) for r in rows], now), [])
        self.assertEqual(patterns([dict(r, sentiment="positive") for r in rows], now), [])

    def test_official_not_complaint(self):
        now = datetime.now(timezone.utc)
        rows = [dict(category="delivery", sentiment="negative", author_token=str(i), published_at=now.isoformat(), source_type="sfda") for i in range(5)]
        self.assertEqual(patterns(rows, now), [])

if __name__ == "__main__":
    unittest.main()
