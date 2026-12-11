import unittest
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from qeu_monitoring import render, historical_alerts

class FakeDB:
    def __init__(self, rows): self.rows = rows; self.filters = {}
    def table(self, name):
        assert name == "qeu_social_monitoring"
        return self
    def select(self, fields): return self
    def eq(self, key, value): self.filters[key] = value; return self
    def order(self, key): return self
    def range(self, start, end): self.bounds = (start, end); return self
    def execute(self):
        rows = [r for r in self.rows if all(r.get(k)==v for k,v in self.filters.items())]
        return SimpleNamespace(data=rows[self.bounds[0]:self.bounds[1]+1])

class FakeUI:
    def __init__(self): self.events = []
    def checkbox(self, *a, **kw): return True
    def __getattr__(self, name):
        return lambda *a, **kw: self.events.append((name,a))

class Integration(unittest.TestCase):
    def test_synthetic_pipeline(self):
        now = datetime.now(timezone.utc)
        coverage = [(now.date()-timedelta(days=i)).isoformat() for i in range(1,30)]
        # Fixture classifier only: not a test of an AI model.
        rows = []
        for i in range(8):
            text = "تأخر التوصيل"
            rows.append(dict(id=i,brand_name="Qeu",is_test=True,source_type="x",sanitized_text=text,category="delivery",sentiment="negative",author_token=str(i),published_at=(now-timedelta(hours=1 if i<5 else 25)).isoformat(),urgency_score=9,evidence_status="verified"))
        rows.append(dict(rows[0], id=99, is_test=False))
        ui = FakeUI()
        render(FakeDB(rows),ui,coverage)
        self.assertIn(("metric",("السجلات المتاحة",8)),ui.events)
        self.assertTrue(any(n=="error" and "red" in a[0] for n,a in ui.events))
        self.assertTrue(any(n=="markdown" and "direction:rtl" in a[0] for n,a in ui.events))
        self.assertEqual(historical_alerts(rows[:8],[],now),[])
        self.assertEqual(historical_alerts([dict(r,evidence_status="claim") for r in rows[:8]],coverage,now)[0][3],"orange")

if __name__ == "__main__":
    unittest.main()
