import unittest
from datetime import datetime, timezone, timedelta
from qeu_monitoring import historical_alerts

class FalsePositive(unittest.TestCase):
    def test_negative_controls(self):
        now = datetime(2026,12,12,12,tzinfo=timezone.utc)
        days = [(now.date()-timedelta(days=i)).isoformat() for i in range(30)]
        def row(i,h=1,**kw):
            return dict(dict(category="delivery",sentiment="negative",author_token=str(i),published_at=(now-timedelta(hours=h)).isoformat(),urgency_score=9,evidence_status="verified"),**kw)
        false = 0
        for i in range(100):
            mode = i%5
            prior = [row(j,25) for j in range(3)]
            current = [row(j) for j in range(5+i%7)]
            coverage = days
            if mode==0: current=[row(0) for j in current]
            elif mode==1: current=[dict(r,evidence_status="claim") for r in current]
            elif mode==2: prior=[]
            elif mode==3: coverage=days[1:]
            else: current=[dict(r,source_type="sfda") for r in current]
            false += any(a[3]=="red" for a in historical_alerts(prior+current,coverage,now))
        print(f"Synthetic negative controls: {false}/100 false red alerts")
        self.assertLessEqual(false,5)
        self.assertTrue(any(a[3]=="red" for a in historical_alerts([row(j,25) for j in range(3)]+[row(j) for j in range(5)],days,now)))
