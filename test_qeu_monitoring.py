import unittest
from datetime import datetime, timezone, timedelta
from qeu_monitoring import patterns, historical_alerts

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

    def test_malformed_records(self):
        now = datetime.now(timezone.utc)
        row = dict(category="delivery", sentiment="negative", author_token="a", published_at=now.isoformat())
        bad = [dict(row, published_at=None), dict(row, published_at="2026-12-11T12:00:00"), dict(row, category=None)]
        self.assertEqual(patterns(bad, now), [])
        coverage = [(now.date()-timedelta(days=i)).isoformat() for i in range(1,30)]
        self.assertEqual(historical_alerts(bad, coverage, now), [])

    def test_official_not_complaint(self):
        now = datetime.now(timezone.utc)
        rows = [dict(category="delivery", sentiment="negative", author_token=str(i), published_at=now.isoformat(), source_type="sfda") for i in range(5)]
        self.assertEqual(patterns(rows, now), [])

    def test_historical(self):
        now = datetime(2026,12,11,12,tzinfo=timezone.utc)
        coverage = [(now.date()-timedelta(days=i)).isoformat() for i in range(1,30)]
        rows = [dict(category="delivery", sentiment="negative", author_token=str(i), published_at=(now-timedelta(hours=1)).isoformat(), urgency_score=9, evidence_status="verified") for i in range(5)]
        rows += [dict(rows[i], published_at=(now-timedelta(hours=25)).isoformat()) for i in range(3)]
        self.assertEqual(historical_alerts(rows, [], now), [])
        self.assertEqual(historical_alerts(rows, coverage, now)[0][3], "red")
        self.assertEqual(historical_alerts([dict(r,evidence_status="claim") for r in rows], coverage, now)[0][3], "orange")
        self.assertEqual(historical_alerts([rows[0]]*10, coverage, now), [])

if __name__ == "__main__":
    unittest.main()
