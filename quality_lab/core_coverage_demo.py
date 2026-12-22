"""Two explicitly fabricated sector scenarios; no real organization or claims."""
from datetime import timedelta
from quality_lab.service_quality import Scope, WEIGHTS
from quality_lab.core_coverage_ledger import DailyEvidence, MetricEvidence, DEFINITIONS, summarize

def _part(total,n,i):
    return total//n+int(i<total%n)

def fixture(scope,start,end,counts,*,complete,transactions,complaints):
    n=(end-start).days
    rows=[]
    for i in range(n):
        if not complete and i==n-1:
            continue # absence of a day, never substitute zero or assert full coverage
        metrics=tuple(MetricEvidence(k,_part(a,n,i),_part(b,n,i),DEFINITIONS[k],f"demo-metric-{i}-{k}")
                      for k,(a,b) in counts.items())
        rows.append(DailyEvidence(scope,start+timedelta(days=i),"complete",f"demo-coverage-{i}",
                                  metrics,_part(transactions,n,i),_part(complaints,n,i),
                                  f"demo-transactions-{i}",f"demo-complaints-{i}"))
    return rows

def scenario(as_of,*,complete):
    scope=Scope("demo","delivery","support")
    start=as_of-timedelta(days=7)
    counts=dict(zip(WEIGHTS,[(82,100),(75,100),(90,100),(85,100),(95,100),(80,100)]))
    before_counts=dict(counts,on_time_resolution=(65,100))
    before_start=start-timedelta(days=7)
    before=summarize(fixture(scope,before_start,start,before_counts,complete=complete,transactions=1000,complaints=12),
                     scope,before_start,start,as_of,tenant="demo",roles={"analyst"})
    after=summarize(fixture(scope,start,as_of,counts,complete=complete,transactions=1000,complaints=8),
                    scope,start,as_of,as_of,tenant="demo",roles={"analyst"})
    government=Scope("demo","appointment","portal")
    government_counts=dict(zip(WEIGHTS,[(88,100),(80,100),(92,100),(90,100),(94,100),(86,100)]))
    public=summarize(fixture(government,start,as_of,government_counts,complete=True,transactions=500,complaints=5),
                     government,start,as_of,as_of,tenant="demo",roles={"analyst"})
    return before,after,public

def volume_scenario(as_of,*,complete):
    """Separate fabricated case: counts increase while transaction-normalized rate falls."""
    scope=Scope("demo","delivery","support")
    start=as_of-timedelta(days=7)
    previous=start-timedelta(days=7)
    counts={k:(80,100) for k in WEIGHTS}
    before=summarize(fixture(scope,previous,start,counts,complete=complete,transactions=1000,complaints=12),
                     scope,previous,start,as_of,tenant="demo",roles={"analyst"})
    after=summarize(fixture(scope,start,as_of,counts,complete=complete,transactions=2000,complaints=16),
                    scope,start,as_of,as_of,tenant="demo",roles={"analyst"})
    return before,after
