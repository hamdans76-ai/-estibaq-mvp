import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch

from quality_lab.core_membership import Membership
from quality_lab.core_pilot_access import PilotEntry,PilotGrant,PilotBatch,plan_binding
from quality_lab.core_pilot_demo import fixture
from quality_lab.core_pilot_store import PilotStore,PilotConfig,empty_checkpoint


class PilotStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=str(Path(self.tmp.name)/"pilot.sqlite")
        self.key=b"x"*32
        self.store=PilotStore(self.path,self.key,"demo-store")
        self.plan,self.coverage,self.survey,end=fixture("retail")
        self.other,self.foreign_coverage,self.foreign_survey,_=fixture("government")
        self.now=datetime.combine(end,datetime.min.time(),timezone.utc)
        self.entry=PilotEntry("demo-retail",1,self.plan)
        self.other_entry=PilotEntry("demo-government",1,self.other)
        self.member=Membership("synthetic-alice",self.plan.scope.tenant,
                               frozenset({"analyst"}),self.now+timedelta(days=1))
        self.grant=PilotGrant(self.member.principal,self.entry.pilot_id,
                              plan_binding(self.entry),self.now-timedelta(days=1),
                              self.now+timedelta(days=1))
        self.config=PilotConfig((self.member,),(self.entry,self.other_entry),(self.grant,))
        self.head=self.store.configure(empty_checkpoint(),self.config,roles={"pilot_admin"})
        self.reads=[]
        self.batch=PilotBatch(tuple(self.coverage),tuple(self.survey))

    def reader(self,entry):
        self.reads.append(entry)
        return self.batch

    def run_pilot(self,head=None,**kw):
        args=dict(principal=self.member.principal,pilot_id=self.entry.pilot_id,
                  now=self.now,read_aggregates=self.reader)
        args.update(kw)
        return self.store.run(self.head if head is None else head,**args)

    def events(self):
        with closing(sqlite3.connect(self.path)) as db:
            return [json.loads(r[0])["event"] for r in db.execute(
                       "SELECT entry FROM pilot_events_v1 ORDER BY seq")]

    def configure(self,config,head=None):
        return self.store.configure(self.head if head is None else head,config,roles={"pilot_admin"})

    def test_restart_retains_config_and_pseudonymous_access(self):
        r=self.run_pilot()
        self.assertEqual(r.outcome,"completed")
        self.assertEqual(r.result["before"]["survey"]["valid"],1260)
        self.assertEqual(r.checkpoint[0],4)
        self.assertEqual(self.reads,[self.entry])
        self.store=PilotStore(self.path,self.key,"demo-store")
        self.assertTrue(self.store.verify(r.checkpoint))
        self.assertFalse(self.store.verify(self.head))
        access=[e["data"] for e in self.events() if e["kind"]=="access"]
        self.assertEqual([e["outcome"] for e in access],["attempt","authorized","completed"])
        self.assertNotIn("synthetic-alice",str(access))
        self.assertNotIn("demo-retail",str(access))
        self.assertNotIn("synthetic-a",str(access))
        self.assertNotIn("1260",str([set(e) for e in access]))
        self.assertEqual(self.run_pilot(r.checkpoint).outcome,"completed")

    def test_persisted_revocation_blocks_new_read(self):
        new=self.configure(replace(self.config,grants=(replace(self.grant,revoked=True),)))
        self.store=PilotStore(self.path,self.key,"demo-store")
        r=self.run_pilot(new)
        self.assertEqual(r.outcome,"denied")
        self.assertIsNone(r.result)
        self.assertFalse(self.reads)
        self.assertTrue(self.store.verify(r.checkpoint))
        self.assertEqual([e["data"]["outcome"] for e in self.events() if e["kind"]=="access"],
                         ["attempt","denied"])

    def test_stale_head_rejected_before_reader_or_admin_update(self):
        r=self.run_pilot()
        self.reads.clear()
        with self.assertRaises(ValueError):
            self.run_pilot()
        with self.assertRaises(ValueError):
            self.configure(self.config)
        self.assertFalse(self.reads)
        self.assertTrue(self.store.verify(r.checkpoint))

    def test_wrong_admin_no_configuration_write(self):
        with self.assertRaises(PermissionError):
            self.store.configure(self.head,self.config,roles={"analyst"})
        self.assertTrue(self.store.verify(self.head))

    def test_invalid_config_no_write(self):
        for bad in (replace(self.config,synthetic=False),
                    replace(self.config,memberships=(self.member,self.member)),
                    replace(self.config,registry=(self.entry,self.entry)),
                    replace(self.config,grants=(self.grant,self.grant)),
                    replace(self.config,memberships=(replace(self.member,principal="real-person"),)),
                    replace(self.config,registry=(replace(self.entry,plan=replace(self.plan,synthetic=False)),))):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                self.configure(bad)
        self.assertTrue(self.store.verify(self.head))

    def test_scope_change_invalidates_old_grant(self):
        new=self.configure(replace(self.config,registry=(replace(self.entry,revision=2),self.other_entry)))
        r=self.run_pilot(new)
        self.assertEqual(r.outcome,"denied")
        self.assertFalse(self.reads)

    def test_cross_tenant_provider_blocked_with_audit(self):
        self.batch=PilotBatch(tuple(self.foreign_coverage),tuple(self.foreign_survey))
        r=self.run_pilot()
        self.assertEqual(r.outcome,"error")
        self.assertIsNone(r.result)
        self.assertTrue(self.store.verify(r.checkpoint))
        self.assertEqual(self.events()[-1]["data"]["outcome"],"error")

    def test_other_pilot_no_grant_denied_before_read(self):
        r=self.run_pilot(pilot_id=self.other_entry.pilot_id)
        self.assertEqual(r.outcome,"denied")
        self.assertFalse(self.reads)

    def test_provider_error_no_raw_details_persisted(self):
        def reader(entry):
            raise ValueError("secret source evidence")
        r=self.run_pilot(read_aggregates=reader)
        self.assertEqual(r.outcome,"error")
        self.assertIsNone(r.result)
        self.assertNotIn("secret source evidence",str(self.events()))

    def test_zero_config_denies_and_persists_audit(self):
        path=str(Path(self.tmp.name)/"empty.sqlite")
        s=PilotStore(path,self.key,"demo-empty")
        r=s.run(empty_checkpoint(),self.member.principal,self.entry.pilot_id,self.now,
                read_aggregates=self.reader)
        self.assertEqual(r.outcome,"denied")
        self.assertEqual(r.checkpoint[0],2)
        self.assertTrue(s.verify(r.checkpoint))
        self.assertFalse(self.reads)

    def test_tampered_config_rejected(self):
        with closing(sqlite3.connect(self.path)) as db,db:
            raw=db.execute("SELECT entry FROM pilot_events_v1 WHERE seq=1").fetchone()[0]
            e=json.loads(raw);e["event"]["data"]["registry"][0][1]=77
            db.execute("UPDATE pilot_events_v1 SET entry=? WHERE seq=1",(json.dumps(e),))
        self.assertFalse(self.store.verify(self.head))
        with self.assertRaises(ValueError):
            self.run_pilot()
        self.assertFalse(self.reads)

    def test_truncated_or_rolled_back_journal_rejected(self):
        r=self.run_pilot()
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("DELETE FROM pilot_events_v1 WHERE seq>1")
        self.assertFalse(self.store.verify(r.checkpoint))
        with self.assertRaises(ValueError):
            self.run_pilot(r.checkpoint)
        # Old head still verifies, which is why only latest externally trusted
        # head may be used; this test intentionally does not adopt it.
        self.assertTrue(self.store.verify(self.head))

    def test_wrong_key_or_store_identity_rejected(self):
        for key,identity in ((b"y"*32,"demo-store"),(self.key,"demo-other")):
            s=PilotStore(self.path,key,identity)
            self.assertFalse(s.verify(self.head))
            with self.assertRaises(ValueError):
                s.run(self.head,self.member.principal,self.entry.pilot_id,self.now,
                      read_aggregates=self.reader)
        self.assertFalse(self.reads)

    def test_missing_database_not_discovered_as_trusted_head(self):
        s=PilotStore(str(Path(self.tmp.name)/"replacement.sqlite"),self.key,"demo-store")
        self.assertFalse(s.verify(self.head))

    def test_audit_insert_failure_rolls_back_and_blocks_result(self):
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("""CREATE TRIGGER simulated_failure BEFORE INSERT ON pilot_events_v1
                          WHEN NEW.seq=4 BEGIN SELECT RAISE(ABORT,'simulated'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.run_pilot()
        self.assertEqual(self.reads,[self.entry])
        self.assertTrue(self.store.verify(self.head))
        self.assertEqual(len(self.events()),1)

    def test_capacity_fail_closed_before_read(self):
        with patch("quality_lab.core_pilot_store.MAX_EVENTS",3):
            with self.assertRaises(ValueError):
                self.run_pilot()
        self.assertFalse(self.reads)
        self.assertTrue(self.store.verify(self.head))

    def test_actual_process_exit_before_commit_rolls_back(self):
        script="""
import os,sys,json
from datetime import datetime
from quality_lab.core_pilot_store import PilotStore
s=PilotStore(sys.argv[1],b'x'*32,'demo-store')
def reader(entry):
    os._exit(73)
s.run(tuple(json.loads(sys.argv[2])),'synthetic-alice','demo-retail',
      datetime.fromisoformat(sys.argv[3]),read_aggregates=reader)
"""
        cp=subprocess.run([sys.executable,"-c",script,self.path,json.dumps(self.head),self.now.isoformat()],
                          check=False,timeout=15)
        self.assertEqual(cp.returncode,73)
        self.store=PilotStore(self.path,self.key,"demo-store")
        self.assertTrue(self.store.verify(self.head))
        self.assertEqual(len(self.events()),1)
        self.assertEqual(self.run_pilot().outcome,"completed")

    def test_actual_exit_after_commit_missing_external_head_fails_closed(self):
        script="""
import os,sys,json
from datetime import datetime
from quality_lab.core_pilot_store import PilotStore
from quality_lab.core_pilot_access import PilotBatch
from quality_lab.core_pilot_demo import fixture
s=PilotStore(sys.argv[1],b'x'*32,'demo-store')
p,c,r,_=fixture('retail')
s.run(tuple(json.loads(sys.argv[2])),'synthetic-alice','demo-retail',
      datetime.fromisoformat(sys.argv[3]),read_aggregates=lambda e:PilotBatch(tuple(c),tuple(r)))
os._exit(74)
"""
        cp=subprocess.run([sys.executable,"-c",script,self.path,json.dumps(self.head),self.now.isoformat()],
                          check=False,timeout=15)
        self.assertEqual(cp.returncode,74)
        self.store=PilotStore(self.path,self.key,"demo-store")
        self.assertFalse(self.store.verify(self.head))
        with self.assertRaises(ValueError):
            self.run_pilot()
        self.assertFalse(self.reads)

    def test_concurrent_revocation_serialized_stale_admin_rejected(self):
        reading=threading.Event();release=threading.Event();attempted=threading.Event()
        completed=[];errors=[]
        def reader(entry):
            reading.set()
            if not release.wait(3):
                raise RuntimeError("test timed out")
            return self.batch
        def run_worker():
            try: completed.append(self.run_pilot(read_aggregates=reader))
            except Exception as e: errors.append(e)
        revoked=replace(self.config,grants=(replace(self.grant,revoked=True),))
        def admin_worker():
            attempted.set()
            try: self.configure(revoked)
            except Exception as e: errors.append(e)
        t=threading.Thread(target=run_worker);t.start()
        self.assertTrue(reading.wait(3))
        a=threading.Thread(target=admin_worker);a.start()
        self.assertTrue(attempted.wait(3))
        release.set()
        t.join(5);a.join(5)
        self.assertFalse(t.is_alive() or a.is_alive())
        self.assertEqual(len(completed),1)
        self.assertEqual(completed[0].outcome,"completed")
        self.assertEqual(len(errors),1)
        self.assertIsInstance(errors[0],ValueError)
        h=self.configure(revoked,completed[0].checkpoint)
        self.assertEqual(self.run_pilot(h).outcome,"denied")

    def test_external_checkpoint_handoff_on_normal_restart(self):
        r=self.run_pilot()
        path=Path(self.tmp.name)/"trusted-head.json"
        with path.open("w") as f:
            json.dump(r.checkpoint,f);f.flush();os.fsync(f.fileno())
        restored=tuple(json.loads(path.read_text()))
        self.store=PilotStore(self.path,self.key,"demo-store")
        self.assertTrue(self.store.verify(restored))
        self.assertEqual(self.run_pilot(restored).outcome,"completed")


if __name__=="__main__":
    unittest.main()
