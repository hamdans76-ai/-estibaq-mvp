"""Actual isolated subprocess operational drills, entirely synthetic."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest

from quality_lab.core_ops_lab import (Metrics,PRINCIPALS,SUBJECTS,backup,health,issue,
                                     provision,request,restore)
from quality_lab.core_ops_services import RPC,SCOPES


TRANSPORT=os.environ.get("ESTIBAQ_OPS_TEST_TRANSPORT","unix")


class OperationsLabTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory(prefix="estibaq-ops-")
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        provision(self.root)
        self.processes={}
        self.addCleanup(self.stop_all)

    def start(self,role,limit=20,window=1.):
        ready=self.root/({"directory":"auth-rpc/service.sock","feed":"feed-rpc/service.sock",
                          "gateway":"run/ready.json"}[role])
        if ready.exists():
            raise ValueError("stale lab readiness")
        process=subprocess.Popen([sys.executable,"-m","quality_lab.core_ops_lab",role,
                                  "--root",str(self.root),"--limit",str(limit),"--window",str(window),"--transport",TRANSPORT],
                                 stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        self.processes[role]=(process,ready)
        deadline=time.monotonic()+6
        while time.monotonic()<deadline:
            if process.poll() is not None:
                raise RuntimeError(process.stderr.read().decode(errors="replace"))
            if ready.exists():
                return process.pid
            time.sleep(.02)
        raise RuntimeError("service readiness deadline")

    def stop(self,role):
        if role not in self.processes:
            return
        process,ready=self.processes.pop(role)
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
        process.stderr.close()
        # Clean TERM must remove the readiness endpoint; abrupt kill still
        # requires explicit operator cleanup after confirmed process exit.
        if process.returncode==0:
            self.assertFalse(ready.exists(),"graceful service stop left stale readiness")
        ready.unlink(missing_ok=True)

    def stop_all(self):
        for role in tuple(self.processes):
            self.stop(role)

    def start_all(self,limit=20,window=1.):
        return [self.start("directory"),self.start("feed"),self.start("gateway",limit,window)]

    def read_metrics(self,count):
        path=self.root/"gateway"/"metrics.json"
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            if path.exists():
                obj=json.loads(path.read_text())
                if obj["requests"]>=count:
                    return obj
            time.sleep(.02)
        raise RuntimeError("metrics deadline")

    def test_three_processes_mutual_tls_and_isolation(self):
        marker=self.root/"run"/"provisioned.json"
        self.assertEqual(marker.stat().st_mode & 0o777,0o600)
        self.assertTrue(json.loads(marker.read_text())["synthetic"])
        pids=self.start_all()
        self.assertEqual(len(set(pids)),3)
        self.assertTrue(health(self.root,TRANSPORT)["healthy"])
        a=request(self.root)
        b=request(self.root,"b",issue(self.root,SUBJECTS[1]))
        self.assertEqual((a[0],b[0]),(200,200))
        self.assertEqual((a[1]["counts"]["accepted"],b[1]["counts"]["accepted"]),(5,5))
        self.assertEqual(request(self.root,"b")[0],403)
        self.assertIn(a[2],("TLSv1.2","TLSv1.3"))
        self.assertEqual((self.root/"auth-rpc"/"service.sock").stat().st_mode & 0o777,0o600)
        metrics=self.read_metrics(3)
        self.assertEqual(metrics["responses"],{"200":2,"403":1})
        audit=(self.root/"gateway"/"audit.jsonl").read_text()
        for secret in (*SUBJECTS,*PRINCIPALS,SCOPES[0].tenant,"طلبي ما وصل","synthetic-author-0"):
            self.assertNotIn(secret,audit)
            self.assertNotIn(secret,json.dumps(metrics))
        print("ESTIBAQ_OPERATIONS_PROCESS",json.dumps(dict(processes=3,tenants=2,
            authorized=2,denied=1,tls=a[2],transport=TRANSPORT,synthetic=True)))

    def test_wrong_service_capability_and_unlisted_scope_are_rejected(self):
        self.start("directory")
        self.start("feed")
        bad=RPC(self.root/"auth-rpc"/"service.sock",self.root/"feed-rpc"/"capability",TRANSPORT)
        with self.assertRaises(RuntimeError):
            bad.call("identity")
        source=RPC(self.root/"feed-rpc"/"service.sock",self.root/"feed-rpc"/"capability",TRANSPORT)
        for fields in (dict(scope=["pilot-demo-other","delivery","support"],roles=["analyst"]),
                       dict(scope=[SCOPES[0].tenant,SCOPES[0].service,SCOPES[0].channel],roles=["viewer"])):
            with self.assertRaises(RuntimeError):
                source.call("read",**fields)

    def test_feed_outage_fails_closed_and_restart_recovers(self):
        self.start_all()
        self.assertEqual(request(self.root)[0],200)
        self.stop("feed")
        self.assertEqual(health(self.root,TRANSPORT),{"identity":"available","source":"unavailable","healthy":False})
        status,body,_=request(self.root)
        self.assertEqual((status,body),(503,{"error":"review_unavailable"}))
        self.assertGreaterEqual(self.read_metrics(2)["service_errors"],1)
        start=time.perf_counter()
        self.start("feed")
        self.assertEqual(request(self.root)[0],200)
        elapsed=round((time.perf_counter()-start)*1000,2)
        self.assertTrue(health(self.root,TRANSPORT)["healthy"])
        print("ESTIBAQ_OPERATIONS_RESTART",json.dumps(dict(local_ms=elapsed,
                        failure_status=503,recovered_status=200,synthetic=True)))

    def test_identity_outage_rejects_and_restart_does_not_restore_revocation(self):
        self.start_all()
        self.assertEqual(request(self.root)[0],200)
        with closing(sqlite3.connect(self.root/"authority"/"directory.sqlite")) as db,db:
            db.execute("UPDATE scope_grant SET revoked=1 WHERE principal=?",(PRINCIPALS[0],))
        self.stop("directory")
        self.assertFalse(health(self.root,TRANSPORT)["healthy"])
        self.assertEqual(request(self.root)[0],403)
        self.start("directory")
        self.assertEqual(request(self.root)[0],403)
        self.assertEqual(request(self.root,"b",issue(self.root,SUBJECTS[1]))[0],200)

    def test_rate_limit_and_recovery_after_window(self):
        self.start_all(limit=3,window=10.)
        token=issue(self.root)
        statuses=[request(self.root,token=token)[0] for _ in range(4)]
        self.assertEqual(statuses,[200,200,200,429])
        self.assertEqual(self.read_metrics(4)["rate_limited"],1)
        time.sleep(10.05)
        self.assertEqual(request(self.root,token=token)[0],200)
        metrics=self.read_metrics(5)
        self.assertEqual(metrics["requests"],5)
        self.assertGreater(metrics["max_rss_kib"],0)
        self.assertGreaterEqual(metrics["max_ms"],metrics["mean_ms"])
        print("ESTIBAQ_OPERATIONS_RATE",json.dumps(dict(statuses=statuses,after_window=200,
                        mean_ms=metrics["mean_ms"],max_rss_kib=metrics["max_rss_kib"],synthetic=True)))

    def test_offline_bundle_latest_pin_and_restore(self):
        older=backup(self.root,1)
        with closing(sqlite3.connect(self.root/"authority"/"directory.sqlite")) as db,db:
            db.execute("UPDATE scope_grant SET revoked=1 WHERE principal=?",(PRINCIPALS[0],))
        latest=backup(self.root,2)
        self.assertNotEqual(older,latest)
        with self.assertRaises(ValueError):
            backup(self.root,1)
        with self.assertRaises(ValueError):
            restore(self.root,2,latest)
        (self.root/"authority"/"directory.sqlite").unlink()
        (self.root/"source"/"feed.sqlite").unlink()
        with self.assertRaises(ValueError):
            restore(self.root,1,older)
        with self.assertRaises(ValueError):
            restore(self.root,2,older)
        self.assertFalse((self.root/"authority"/"directory.sqlite").exists())
        restore(self.root,2,latest)
        self.start_all()
        self.assertEqual(request(self.root)[0],403)
        self.assertEqual(request(self.root,"b",issue(self.root,SUBJECTS[1]))[0],200)

    def test_metric_limit_bound_and_counter_without_credentials(self):
        now=[0.]
        m=Metrics(limit=2,clock=lambda:now[0])
        self.assertTrue(m.allow())
        self.assertTrue(m.allow())
        self.assertFalse(m.allow())
        now[0]=1.
        self.assertTrue(m.allow())
        m.record(429,1.2)
        m.record(503,3.4)
        self.assertEqual(m.report()["rate_limited"],1)
        self.assertEqual(m.report()["service_errors"],1)


if __name__=="__main__":
    unittest.main()
