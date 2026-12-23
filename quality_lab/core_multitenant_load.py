"""Reproducible local multi-tenant concurrency drill; no network or real data.

Uses real Python pipeline and SQLite journal, a deterministic mock semantic
encoder, fictional identities and datasets. Timings are descriptive; no SLA.
Shared-checkpoint contention is deliberately observed, not bypassed.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import hmac
import json
from pathlib import Path
from secrets import token_bytes
from statistics import median
from tempfile import TemporaryDirectory
from threading import Barrier, Lock
from time import perf_counter

from quality_lab.core_access_audit import audited_run
from quality_lab.core_knowledge import Document
from quality_lab.core_membership import Membership, resolve
from quality_lab.core_pilot import evaluate_pilot
from quality_lab.core_pilot_access import PilotBatch, PilotEntry, PilotGrant, plan_binding
from quality_lab.core_pilot_demo import fixture
from quality_lab.core_pilot_store import PilotConfig, PilotStore, empty_checkpoint
from quality_lab.service_quality import Scope, Snapshot, WEIGHTS

NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
CASES = (
    ("delivery_delay", "طلبي ما وصل"),
    ("double_charge", "ماني راضي خصموا المبلغ مرتين"),
    ("app_failure", "ماني راضي التطبيق ما يشتغل"),
)
DENIED = ("viewer", "revoked", "foreign_membership", "foreign_snapshot")


def _require(ok, message):
    if not ok:
        raise RuntimeError(message)


def _bounded_int(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("bounded lab workload required")


def _pct95(values):
    values=sorted(values)
    # Nearest rank, not interpolated.
    return values[(95*len(values)+99)//100-1]


def _timings(samples):
    return dict(median_ms=round(1000*median(samples),3),
                p95_ms=round(1000*_pct95(samples),3),
                max_ms=round(1000*max(samples),3))


def _tenants(n, rows_per):
    """Mixed corpus with colliding source IDs across fictional tenants."""
    rows, docs, scopes, principals, snapshots, expected, memberships=[],[],[],[],[],[],[]
    for i in range(n):
        tenant=f"pilot-demo-load-{i}"
        scope=Scope(tenant,"service","support")
        principal=f"synthetic-load-{i}"
        scopes.append(scope); principals.append(principal)
        for name,role,revoked in ((principal,"analyst",False),
                                   (principal+"-viewer","viewer",False),
                                   (principal+"-revoked","analyst",True)):
            memberships.append(Membership(name,tenant,frozenset({role}),
                                          NOW+timedelta(days=1),revoked))
        issue,text=CASES[i%len(CASES)]
        n_negative=rows_per//2+i
        own=[dict(scope=scope,tenant=tenant,is_test=True,kind="complaint",
                  source_type="support",source_id=f"same-id-{j}",
                  text=text if j<n_negative else "هل طلبي ما وصل",
                  author_token=f"same-token-{j}",published_at=NOW.isoformat())
             for j in range(rows_per)]
        rows.extend(own+[dict(own[0]),dict(own[-1],source_id="non-test",is_test=False)])
        marker=f"سياسة الخدمة scoped-marker-{i}"
        docs.extend((Document(tenant,"shared-doc-id",marker,frozenset({"analyst"})),
                     Document(tenant,"restricted","restricted-marker",frozenset({"admin"})),
                     Document(tenant,"non-test-doc","non-test-marker",frozenset({"analyst"}),False)))
        score=60+i
        snapshots.append(Snapshot(scope,NOW.date()-timedelta(days=7),NOW.date(),
                                  {k:(score,100) for k in WEIGHTS},True))
        expected.append((issue,n_negative,marker,score))
    return rows,docs,scopes,principals,snapshots,expected,tuple(memberships)


def pipeline_load(tenants=8, rows_per_tenant=100, requests_per_tenant=4, workers=4):
    """Exercise concurrent membership, NLP, risk, quality, retrieval and audit.

    Each round sees the same read-only mixed synthetic corpus. Admission
    denies before consuming protected iterators. All results and encoder inputs
    are checked, not just HTTP-like success counts. No real BGE or HTTP.
    """
    _bounded_int(tenants,2,16)
    _bounded_int(rows_per_tenant,32,500)
    _bounded_int(requests_per_tenant,1,8)
    _bounded_int(workers,1,16)
    if tenants*(rows_per_tenant+2)>10000:
        raise ValueError("mixed corpus exceeds text-risk bound")
    rows,docs,scopes,principals,snapshots,expected,memberships=_tenants(tenants,rows_per_tenant)
    jobs=[(i,"allowed") for _ in range(requests_per_tenant) for i in range(tenants)]
    jobs.extend((i,kind) for kind in DENIED for i in range(tenants))
    if workers>len(jobs):
        raise ValueError("workers exceed requests")
    key=token_bytes(32)
    audit=[]
    gate=Lock()
    active=peak=0
    barrier=Barrier(workers)
    def token(value):
        return hmac.new(key,value.encode(),sha256).hexdigest()
    def lookup(principal,tenant):
        return resolve(memberships,principal,tenant,NOW)
    def sink(event):
        with gate:
            audit.append(event)
    def protected():
        raise RuntimeError("denied request read protected inputs")
        yield None
    def worker(seq,i,kind,submitted):
        nonlocal active,peak
        with gate:
            active+=1
            peak=max(active,peak)
        try:
            if seq<workers:
                barrier.wait(timeout=15)
            start=perf_counter()
            scope,principal=scopes[i],principals[i]
            issue,count,marker,score=expected[i]
            snapshot=snapshots[i]
            encoded=[]
            def encoder(texts):
                _require(list(texts)==["سياسة الخدمة",marker],"foreign or restricted encoder input")
                encoded.append(True)
                return [[1.,0.],[1.,0.]]
            if kind=="viewer":
                principal+="-viewer"
            elif kind=="revoked":
                principal+="-revoked"
            elif kind=="foreign_membership":
                principal=principals[(i+1)%tenants]
            elif kind=="foreign_snapshot":
                snapshot=snapshots[(i+1)%tenants]
            try:
                result=audited_run(principal,scope.tenant,lookup,
                                   rows if kind=="allowed" else protected(),
                                   docs if kind=="allowed" else protected(),NOW,
                                   query="سياسة الخدمة",snapshot=snapshot,
                                   encoder=encoder,text_risk_scope=scope,
                                   audit_sink=sink,audit_key=key)
            except PermissionError:
                _require(kind!="allowed" and not encoded,"unexpected denial or encoder read")
                outcome="denied"
            else:
                _require(kind=="allowed","unauthorized result")
                _require(encoded==[True],"unexpected encoder call count")
                _require(result["intake"]["duplicates"]==1 and result["intake"]["conflicts"]==[],
                         "duplicate or conflict result mismatch")
                _require(len(result["nlp"])==rows_per_tenant and
                         result["risk"]["accepted"]==rows_per_tenant,"tenant row count mismatch")
                _require([(r["source"],r["evidence"]) for r in result["knowledge"]]==
                         [("shared-doc-id",marker)],"tenant knowledge mismatch")
                _require(result["quality"]["score"]==score,"tenant quality mismatch")
                review=result["text_risk_review"]
                daily=review["daily"]
                _require(review["status"]=="review_only" and not review["auto_alert"]
                         and daily["scoped_records"]==rows_per_tenant
                         and daily["text_candidates"]==count and daily["abstained"]==rows_per_tenant-count
                         and daily["review_candidates"]==[
                             dict(issue=issue,distinct_author_tokens=count,review_tier="orange",
                                  status="pending_human_review")],"scoped risk result mismatch")
                _require(result["learning"]=="awaiting_reviewed_holdout","learning state mismatch")
                outcome="completed"
            end=perf_counter()
            return outcome,end-start,end-submitted,(token(principal),token(scope.tenant),outcome)
        finally:
            with gate:
                active-=1
    start=perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        fs=[pool.submit(worker,seq,i,kind,perf_counter()) for seq,(i,kind) in enumerate(jobs)]
        results=[f.result(timeout=120) for f in fs]
    elapsed=perf_counter()-start
    counts=Counter(r[0] for r in results)
    _require(counts=={"completed":tenants*requests_per_tenant,"denied":tenants*len(DENIED)},
             "unexpected outcome totals")
    _require(Counter(r[3] for r in results)==Counter(
        (a["principal_token"],a["tenant_token"],a["outcome"]) for a in audit),
        "audit/request association mismatch")
    _require(all(set(a)=={"principal_token","tenant_token","timestamp","action","outcome"} and
                 a["action"]=="pipeline_access" for a in audit),"audit schema mismatch")
    ok=[r for r in results if r[0]=="completed"]
    return dict(synthetic=True,tenants=tenants,workers=workers,peak_inflight=peak,
                rows_per_tenant=rows_per_tenant,mixed_input_rows=len(rows),requests=len(jobs),
                completed=counts["completed"],expected_denials=counts["denied"],
                verified_audit_events=len(audit),unexpected_outcomes=0,
                elapsed_ms=round(elapsed*1000,3),
                completed_per_second=round(len(ok)/elapsed,3),
                completed_service=_timings([r[1] for r in ok]),
                completed_queue_inclusive=_timings([r[2] for r in ok]),
                mock_encoder=True,production_capacity_established=False)


def _pilot_fixtures(n):
    plan,coverage,survey,end=fixture("retail")
    now=datetime.combine(end,datetime.min.time(),timezone.utc)
    entries=[];members=[];grants=[];batches=[];expected=[]
    for i in range(n):
        scope=replace(plan.scope,tenant=f"pilot-demo-load-{i}")
        scoped=replace(plan,scope=scope)
        entry=PilotEntry(f"demo-load-{i}",1,scoped)
        member=Membership(f"synthetic-load-{i}",scope.tenant,
                          frozenset({"analyst"}),now+timedelta(days=1))
        grant=PilotGrant(member.principal,entry.pilot_id,plan_binding(entry),
                         now-timedelta(days=1),now+timedelta(days=1))
        # Unique measure per scope makes accidental cross-return observable.
        c=tuple(replace(r,scope=scope,metrics=tuple(
            replace(m,favourable=60+i) if m.metric=="on_time_resolution" else m for m in r.metrics))
                for r in coverage)
        s=tuple(replace(r,scope=scope) for r in survey)
        batch=PilotBatch(c,s)
        entries.append(entry);members.append(member);grants.append(grant);batches.append(batch)
        expected.append(evaluate_pilot(scoped,c,s,end,tenant=scope.tenant,roles={"analyst"}))
    _require(len({r["before"]["quality"]["score"] for r in expected})==n,
             "fixture reports must be distinguishable")
    return now,entries,members,grants,batches,expected


def journal_contention(tenants=8):
    """Same trusted shared head: exactly one commit, other contenders fail closed."""
    _bounded_int(tenants,2,16)
    now,entries,members,grants,batches,expected=_pilot_fixtures(tenants)
    lock=Lock()
    barrier=Barrier(tenants)
    read=[]
    with TemporaryDirectory() as tmp:
        store=PilotStore(Path(tmp)/"shared.sqlite",token_bytes(32),"demo-shared-load")
        base=store.configure(empty_checkpoint(),PilotConfig(tuple(members),tuple(entries),tuple(grants)),
                             roles={"pilot_admin"})
        def worker(i):
            def provider(entry):
                _require(entry==entries[i],"wrong pilot registry entry")
                with lock:
                    read.append(i)
                return batches[i]
            barrier.wait(timeout=15)
            try:
                result=store.run(base,members[i].principal,entries[i].pilot_id,now,
                                 read_aggregates=provider)
            except ValueError as exc:
                if str(exc)!="invalid pilot journal or checkpoint":
                    raise
                return None
            _require(result.outcome=="completed" and result.result==expected[i],
                     "shared journal returned wrong aggregate")
            return i,result.checkpoint
        start=perf_counter()
        with ThreadPoolExecutor(max_workers=tenants) as pool:
            results=list(pool.map(worker,range(tenants)))
        elapsed=perf_counter()-start
        accepted=[r for r in results if r is not None]
        _require(len(accepted)==1 and read==[accepted[0][0]],"shared stale-head isolation failed")
        head=accepted[0][1]
        _require(head[0]==4 and store.verify(head) and not store.verify(base),"shared checkpoint mismatch")
        return dict(synthetic=True,tenants=tenants,concurrent_attempts=tenants,
                    completed=1,stale_checkpoint_rejections=tenants-1,
                    provider_reads=len(read),journal_events=head[0],
                    elapsed_ms=round(elapsed*1000,3),automatic_retry=False,
                    production_capacity_established=False)


def independent_journals(tenants=8,valid_requests=3):
    """One existing offline journal per scope; not a deployed sharding router."""
    _bounded_int(tenants,2,16)
    _bounded_int(valid_requests,1,8)
    now,entries,members,grants,batches,expected=_pilot_fixtures(tenants)
    barrier=Barrier(tenants)
    with TemporaryDirectory() as tmp:
        stores=[];heads=[]
        for i in range(tenants):
            store=PilotStore(Path(tmp)/f"journal-{i}.sqlite",token_bytes(32),f"demo-store-{i}")
            head=store.configure(empty_checkpoint(),PilotConfig((members[i],),(entries[i],),(grants[i],)),
                                 roles={"pilot_admin"})
            stores.append(store);heads.append(head)
        def worker(i):
            store,head=stores[i],heads[i]
            reads=0
            def provider(entry):
                nonlocal reads
                _require(entry==entries[i],"wrong independent pilot entry")
                reads+=1
                return batches[i]
            barrier.wait(timeout=15)
            times=[]
            for _ in range(valid_requests):
                t=perf_counter()
                result=store.run(head,members[i].principal,entries[i].pilot_id,now,
                                 read_aggregates=provider)
                times.append(perf_counter()-t)
                _require(result.outcome=="completed" and result.result==expected[i],
                         "independent journal result mismatch")
                head=result.checkpoint
            foreign=(i+1)%tenants
            denied=store.run(head,members[foreign].principal,entries[i].pilot_id,now,
                             read_aggregates=provider)
            _require(denied.outcome=="denied" and denied.result is None and reads==valid_requests,
                     "foreign principal read/delivery")
            error=store.run(denied.checkpoint,members[i].principal,entries[i].pilot_id,now,
                            read_aggregates=lambda _:batches[foreign])
            _require(error.outcome=="error" and error.result is None,
                     "foreign provider delivered aggregates")
            _require(error.checkpoint[0]==1+3*valid_requests+2+3 and store.verify(error.checkpoint),
                     "independent journal integrity mismatch")
            return times,error.checkpoint[0]
        start=perf_counter()
        with ThreadPoolExecutor(max_workers=tenants) as pool:
            results=list(pool.map(worker,range(tenants)))
        elapsed=perf_counter()-start
        samples=[t for times,_ in results for t in times]
        return dict(synthetic=True,tenants=tenants,completed=len(samples),
                    expected_denials=tenants,foreign_provider_rejections=tenants,
                    verified_journals=len(results),journal_events=sum(n for _,n in results),
                    elapsed_ms=round(elapsed*1000,3),completed_service=_timings(samples),
                    production_capacity_established=False)


def load_matrix():
    """Fixed 16-tenant workload; three repeats per worker count after warm-up."""
    import os
    import platform
    data=dict(synthetic=True,environment=dict(python=platform.python_version(),
                  logical_cpus=os.cpu_count(),platform=platform.platform()),
              pipeline=[],shared=[],independent=[])
    pipeline_load(4,32,1,2)
    for workers in (1,4,8,16):
        runs=[pipeline_load(16,100,4,workers) for _ in range(3)]
        data["pipeline"].append(dict(workers=workers,runs=runs,
            median_elapsed_ms=round(median(r["elapsed_ms"] for r in runs),3),
            median_completed_per_second=round(median(r["completed_per_second"] for r in runs),3),
            median_service_p95_ms=round(median(r["completed_service"]["p95_ms"] for r in runs),3),
            median_queue_p95_ms=round(median(r["completed_queue_inclusive"]["p95_ms"] for r in runs),3)))
    for n in (4,8,16):
        data["shared"].append(journal_contention(n))
        data["independent"].append(independent_journals(n,3))
    return data


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix",action="store_true",help="fixed repeated benchmark matrix")
    parser.add_argument("--tenants",type=int,default=8)
    parser.add_argument("--rows",type=int,default=100)
    parser.add_argument("--requests",type=int,default=4)
    parser.add_argument("--workers",type=int,default=4)
    args=parser.parse_args()
    result=(load_matrix() if args.matrix else
            dict(pipeline=pipeline_load(args.tenants,args.rows,args.requests,args.workers),
                 shared=journal_contention(args.tenants),independent=independent_journals(args.tenants)))
    print(json.dumps(result,sort_keys=True,indent=2))
