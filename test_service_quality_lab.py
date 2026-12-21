import unittest
from dataclasses import replace
from datetime import date,datetime,timedelta,timezone
from quality_lab.service_quality import *
from quality_lab.service_quality_demo import demo

class ServiceQualityTests(unittest.TestCase):
    def setUp(self):
        self.scope=Scope("demo","delivery","all")
        self.a=Snapshot(self.scope,date(2026,11,1),date(2026,11,15),
                        {k:(80,100) for k in WEIGHTS},True)
        self.b=replace(self.a,start=self.a.end,end=date(2026,11,29))
        self.now=datetime(2026,11,29,12,tzinfo=timezone.utc)
    def test_weight_sum(self): self.assertEqual(sum(WEIGHTS.values()),100)
    def test_reference(self): self.assertEqual(measure(self.a)["score"],80)
    def test_weighted(self):
        b=replace(self.a,counts=dict(self.a.counts,csat=(100,100)))
        self.assertEqual(measure(b)["score"],85)
    def test_missing(self):
        b=replace(self.a,counts={k:v for k,v in self.a.counts.items() if k!="csat"})
        self.assertIsNone(measure(b)["score"])
        self.assertEqual(measure(b)["ready_weight"],75)
    def test_small(self):
        self.assertIsNone(measure(replace(self.a,counts=dict(self.a.counts,csat=(19,19))))["score"])
    def test_zero(self):
        self.assertIsNone(measure(replace(self.a,counts=dict(self.a.counts,csat=(0,0))))["score"])
    def test_invalid(self):
        for p in [(101,100),(-1,10),(True,100),(1,0),(1.5,100)]:
            with self.assertRaises(ValueError): measure(replace(self.a,counts=dict(self.a.counts,csat=p)))
    def test_coverage(self):
        self.assertIsNone(measure(replace(self.a,coverage_confirmed=False))["score"])
    def test_live_rejected(self):
        with self.assertRaises(ValueError): measure(replace(self.a,synthetic=False))
    def test_scope(self):
        with self.assertRaises(ValueError): compare(self.a,replace(self.b,scope=Scope("other","delivery","all")))
    def test_overlap(self):
        with self.assertRaises(ValueError): compare(self.a,self.a)
    def test_unequal_period(self):
        with self.assertRaises(ValueError): compare(self.a,replace(self.b,end=date(2026,11,30)))
    def test_decline(self):
        for score,level in [(75,"yellow"),(70,"orange"),(76,"none"),(90,"none")]:
            b=replace(self.b,counts={k:(score,100) for k in WEIGHTS})
            self.assertEqual(compare(self.a,b)["level"],level)
    def test_no_compare(self):
        self.assertEqual(compare(self.a,replace(self.b,coverage_confirmed=False))["level"],"insufficient_data")
    def test_signals_isolation(self):
        rows=[dict(scope=Scope("other","delivery","all"),is_test=True,category="delivery",
                   author_token=str(i),sentiment="negative",published_at=self.now.isoformat()) for i in range(5)]
        self.assertEqual(signals(self.scope,rows,Coverage(self.scope,()),self.now)["patterns"],[])
        rows=[dict(r,scope=self.scope,is_test=False) for r in rows]
        self.assertEqual(signals(self.scope,rows,Coverage(self.scope,()),self.now)["patterns"],[])
    def test_coverage_scope(self):
        days=tuple((self.now.date()-timedelta(days=i)).isoformat() for i in range(30))
        self.assertFalse(signals(self.scope,[],Coverage(Scope("other","delivery","all"),days),self.now)["coverage_complete"])
        self.assertTrue(signals(self.scope,[],Coverage(self.scope,days),self.now)["coverage_complete"])
    def test_opportunities(self):
        rows=[dict(scope=self.scope,is_test=True,kind="suggestion",category="pickup",
                   author_token=str(i),source_type="qr" if i%2 else "survey",
                   published_at=self.now.isoformat()) for i in range(3)]
        self.assertEqual(len(opportunities(self.scope,rows,self.now,{"pickup"})),1)
        self.assertEqual(opportunities(self.scope,[rows[0]]*10,self.now,{"pickup"}),[])
        self.assertEqual(opportunities(self.scope,[dict(r,source_type="qr") for r in rows],self.now,{"pickup"}),[])
        self.assertEqual(opportunities(self.scope,rows,self.now,set()),[])
        self.assertEqual(opportunities(self.scope,[dict(r,is_test=False) for r in rows],self.now,{"pickup"}),[])
        self.assertEqual(opportunities(self.scope,[dict(r,published_at="bad") for r in rows],self.now,{"pickup"}),[])
    def test_improvement(self):
        c=Improvement(self.scope,"x","ops","csat","fix",self.b.start)
        with self.assertRaises(ValueError): verify(c,self.a,self.b)
        c=implement(c,self.b.start)
        _,result=verify(c,self.a,replace(self.b,counts=dict(self.b.counts,csat=(90,100))))
        self.assertEqual(result["delta"],10)
        self.assertFalse(result["causality_established"])
        _,result=verify(c,self.a,self.b)
        self.assertEqual(result["status"],"no_improvement")
    def test_demo(self):
        d=demo()
        self.assertEqual(d["before"]["score"],80)
        self.assertEqual(d["after"]["score"],82)
        self.assertEqual(d["decline"]["level"],"orange")
        self.assertEqual(d["alerts"]["historical"][0][3],"red")
        self.assertEqual(d["improvement"]["delta"],10)
        self.assertEqual(len(d["opportunities"]),1)

if __name__=="__main__": unittest.main()
