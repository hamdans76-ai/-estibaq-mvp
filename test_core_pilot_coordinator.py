import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from secrets import token_bytes
from tempfile import TemporaryDirectory
from threading import Barrier, Event, Lock
from time import perf_counter
import unittest
from unittest.mock import patch

from quality_lab.core_multitenant_load import _pilot_fixtures
from quality_lab.core_pilot_coordinator import (
    AdmissionRejected, PilotCoordinator, PilotRoute, RecoveryRequired,
)
from quality_lab.core_pilot_handoff import LocalHandoff
from quality_lab.core_pilot_store import PilotConfig, PilotStore, empty_checkpoint


class Lab:
    def __init__(self, root, tenants):
        self.now, self.entries, self.members, self.grants, self.batches, self.expected = _pilot_fixtures(tenants)
        self.configs, self.routes, self.reads = [], [], []
        self.lock = Lock()
        for i, entry in enumerate(self.entries):
            directory = Path(root)/f"head-{i}"
            directory.mkdir()
            store = PilotStore(Path(root)/f"db-{i}.sqlite", token_bytes(32), f"demo-coordinator-{i}")
            handoff = LocalHandoff(directory)
            handoff.initialize(empty_checkpoint())
            cfg = PilotConfig((self.members[i],), (entry,), (self.grants[i],))
            self.configs.append(cfg)
            def provider(e, index=i):
                if e.plan.scope != self.entries[index].plan.scope:
                    raise RuntimeError("incorrect fixture route")
                with self.lock:
                    self.reads.append(index)
                return self.batches[index]
            self.routes.append(PilotRoute(entry, store, handoff, provider))
        self.coordinator = self.make()
        for i in range(tenants):
            self.coordinator.configure(self.entries[i].pilot_id, self.configs[i], roles={"pilot_admin"})

    def make(self, **kw):
        return PilotCoordinator(tuple(self.routes), clock=lambda:self.now, **kw)

    def run(self, i, c=None, principal=None):
        return (c or self.coordinator).run(principal or self.members[i].principal, self.entries[i].pilot_id)


def coordinated_drill(tenants=16):
    """Same scope requests share a trusted head, unlike prior stale-head drill."""
    with TemporaryDirectory() as tmp:
        lab = Lab(tmp, tenants)
        c = lab.make(max_admitted=64, per_route=4, wait_seconds=5)
        tasks = [(i, mode) for i in range(tenants) for mode in range(4)]
        barrier = Barrier(len(tasks))
        def worker(task):
            i, mode = task
            barrier.wait(timeout=10)
            return i, mode, lab.run(i, c, principal=lab.members[(i+1)%tenants].principal if mode==3 else None)
        start = perf_counter()
        with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
            results = list(pool.map(worker,tasks))
        elapsed = perf_counter()-start
        completed=denied=0
        for i, mode, result in results:
            if mode==3:
                if result.outcome!="denied" or result.result is not None:
                    raise RuntimeError("foreign principal reached result")
                denied+=1
            else:
                if result.outcome!="completed" or result.result!=lab.expected[i]:
                    raise RuntimeError("authorized scoped result mismatch")
                completed+=1
        events=0
        for r in lab.routes:
            head=r.handoff.checkpoint()
            if head[0]!=12 or not r.store.verify(head) or r.handoff.pending_path.exists():
                raise RuntimeError("trusted head mismatch")
            events+=head[0]
        if sorted(lab.reads)!=sorted([i for i in range(tenants) for _ in range(3)]):
            raise RuntimeError("provider read mismatch")
        return dict(tenants=tenants,submitted=len(tasks),completed=completed,foreign_denied=denied,
                    provider_reads=len(lab.reads),verified_events=events,unexpected_outcomes=0,
                    elapsed_ms=round(elapsed*1000,3),synthetic=True,production_capacity_established=False)


class CoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.lab=Lab(self.tmp.name,2)

    def test_concurrent_exact_head_and_isolation(self):
        result=coordinated_drill(4)
        self.assertEqual((result["completed"],result["foreign_denied"],result["verified_events"]),(12,4,48))

    def test_unknown_route_and_foreign_principal_never_read(self):
        with self.assertRaises(PermissionError):
            self.lab.coordinator.run(self.lab.members[0].principal,"demo-unknown")
        result=self.lab.run(0,principal=self.lab.members[1].principal)
        self.assertEqual(result.outcome,"denied")
        self.assertEqual(self.lab.reads,[])
        self.assertEqual(self.lab.routes[0].handoff.checkpoint()[0],3)

    def test_queue_bound_and_independent_tenant(self):
        started, release=Event(),Event()
        route=self.lab.routes[0]
        def slow(entry):
            started.set()
            if not release.wait(5):
                raise RuntimeError("test failed")
            return route.read_aggregates(entry)
        self.lab.routes[0]=replace(route,read_aggregates=slow)
        c=self.lab.make(max_admitted=2,per_route=1)
        with ThreadPoolExecutor(max_workers=2) as pool:
            f=pool.submit(self.lab.run,0,c)
            try:
                self.assertTrue(started.wait(5))
                with self.assertRaises(AdmissionRejected):
                    self.lab.run(0,c)
                self.assertEqual(self.lab.run(1,c).outcome,"completed")
            finally:
                release.set()
            self.assertEqual(f.result().outcome,"completed")
        self.assertEqual(self.lab.run(0,c).outcome,"completed")

    def test_global_bound_releases(self):
        started,release=Event(),Event()
        route=self.lab.routes[0]
        def slow(entry):
            started.set()
            if not release.wait(5):
                raise RuntimeError("test timeout")
            return route.read_aggregates(entry)
        self.lab.routes[0]=replace(route,read_aggregates=slow)
        c=self.lab.make(max_admitted=1,per_route=1)
        with ThreadPoolExecutor(max_workers=1) as pool:
            f=pool.submit(self.lab.run,0,c)
            try:
                self.assertTrue(started.wait(5))
                with self.assertRaises(AdmissionRejected):
                    self.lab.run(1,c)
                self.assertEqual(self.lab.routes[1].handoff.checkpoint()[0],1)
            finally:
                release.set()
            self.assertEqual(f.result().outcome,"completed")
        self.assertEqual(self.lab.run(1,c).outcome,"completed")

    def test_wait_deadline_and_separate_instances(self):
        started,release=Event(),Event()
        route=self.lab.routes[0]
        def slow(entry):
            started.set()
            if not release.wait(5):
                raise RuntimeError("test timeout")
            return route.read_aggregates(entry)
        self.lab.routes[0]=replace(route,read_aggregates=slow)
        c=self.lab.make(wait_seconds=0.05)
        other=self.lab.make()
        with ThreadPoolExecutor(max_workers=1) as pool:
            f=pool.submit(self.lab.run,0,c)
            try:
                self.assertTrue(started.wait(5))
                before=perf_counter()
                with self.assertRaises(AdmissionRejected):
                    self.lab.run(0,c)
                self.assertLess(perf_counter()-before,1)
                with self.assertRaises(AdmissionRejected):
                    self.lab.run(0,other)
            finally:
                release.set()
            self.assertEqual(f.result().outcome,"completed")
        self.assertEqual(self.lab.run(0,other).outcome,"completed")

    def test_expiration_and_revocation(self):
        c=self.lab.coordinator
        self.lab.now=self.lab.grants[0].expires_at
        self.assertEqual(self.lab.run(0,c).outcome,"denied")
        self.lab.now=self.lab.grants[0].not_before
        cfg=replace(self.lab.configs[0],grants=(replace(self.lab.grants[0],revoked=True),))
        c.configure(self.lab.entries[0].pilot_id,cfg,roles={"pilot_admin"})
        self.assertEqual(self.lab.run(0,c).outcome,"denied")
        self.assertEqual(self.lab.reads,[])

    def test_queued_request_rechecks_expiration(self):
        started,release,queued=Event(),Event(),Event()
        route=self.lab.routes[0]
        def slow(entry):
            started.set()
            if not release.wait(5):
                raise RuntimeError("test timeout")
            return route.read_aggregates(entry)
        self.lab.routes[0]=replace(route,read_aggregates=slow)
        c=self.lab.make(wait_seconds=2)
        lane=c._lanes[route.entry.pilot_id]
        original=lane.writer
        class ObservedLock:
            def acquire(self, **kwargs):
                if started.is_set():
                    queued.set()
                return original.acquire(**kwargs)
            def release(self):
                return original.release()
        lane.writer=ObservedLock()
        with ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(self.lab.run,0,c)
            try:
                self.assertTrue(started.wait(5))
                second=pool.submit(self.lab.run,0,c)
                self.assertTrue(queued.wait(5))
                self.lab.now=self.lab.grants[0].expires_at
            finally:
                release.set()
            self.assertEqual(first.result().outcome,"completed")
            self.assertEqual(second.result().outcome,"denied")
        self.assertEqual(self.lab.reads,[0])

    def test_commit_without_settlement_requires_explicit_recovery(self):
        r=self.lab.routes[0]
        c=self.lab.coordinator
        with patch.object(r.handoff,"settle",side_effect=OSError("injected interrupted handoff")):
            with self.assertRaises(RecoveryRequired):
                self.lab.run(0)
        self.assertEqual(self.lab.reads,[0])
        self.assertTrue(r.handoff.pending_path.exists())
        with self.assertRaises(RecoveryRequired):
            self.lab.run(0)
        self.assertEqual(self.lab.reads,[0])
        with self.assertRaises(PermissionError):
            c.recover(r.entry.pilot_id,roles={"analyst"})
        rec=c.recover(r.entry.pilot_id,roles={"pilot_admin"})
        self.assertEqual(rec.status,"committed")
        self.assertTrue(r.store.verify(rec.checkpoint))
        self.assertFalse(r.handoff.pending_path.exists())
        self.assertEqual(self.lab.reads,[0])
        self.assertEqual(self.lab.run(0).outcome,"completed")

    def test_untrusted_database_advance_is_not_adopted(self):
        r=self.lab.routes[0]
        trusted=r.handoff.checkpoint()
        r.store.run(trusted,self.lab.members[0].principal,r.entry.pilot_id,self.lab.now,
                    read_aggregates=r.read_aggregates)
        with self.assertRaises(RecoveryRequired):
            self.lab.run(0)
        self.assertEqual(r.handoff.checkpoint(),trusted)
        self.assertEqual(self.lab.reads,[0])

    def test_wrong_provider_and_wrong_config(self):
        route=self.lab.routes[0]
        self.lab.routes[0]=replace(route,read_aggregates=lambda e:self.lab.batches[1])
        c=self.lab.make()
        result=self.lab.run(0,c)
        self.assertEqual((result.outcome,result.result),("error",None))
        self.assertTrue(route.store.verify(route.handoff.checkpoint()))
        with self.assertRaises(ValueError):
            c.configure(route.entry.pilot_id,self.lab.configs[1],roles={"pilot_admin"})
        with self.assertRaises(PermissionError):
            c.configure(route.entry.pilot_id,self.lab.configs[0],roles={"analyst"})

    def test_missing_checkpoint_and_duplicate_route_refused(self):
        r=self.lab.routes[0]
        with self.assertRaises(ValueError):
            PilotCoordinator((r,r))
        r.handoff.head_path.unlink()
        with self.assertRaises(RecoveryRequired):
            self.lab.run(0)
        self.assertEqual(self.lab.reads,[])

    def test_cross_process_lock(self):
        # Actual separate Linux process holds the same flock while waiting for parent.
        import fcntl
        import multiprocessing
        route=self.lab.routes[0]
        path=route.handoff.directory/"pilot-coordinator.lock"
        context=multiprocessing.get_context("fork")
        started,release=context.Event(),context.Event()
        def hold():
            fd=os.open(path,os.O_RDWR)
            try:
                fcntl.flock(fd,fcntl.LOCK_EX)
                started.set()
                release.wait(5)
            finally:
                os.close(fd)
        child=context.Process(target=hold)
        child.start()
        try:
            self.assertTrue(started.wait(5))
            with self.assertRaises(AdmissionRejected):
                self.lab.run(0)
            self.assertEqual(self.lab.reads,[])
        finally:
            release.set()
            child.join(5)
            if child.is_alive():
                child.terminate()
                child.join()
        self.assertEqual(child.exitcode,0)
        self.assertEqual(self.lab.run(0).outcome,"completed")


if __name__=="__main__":
    unittest.main()
