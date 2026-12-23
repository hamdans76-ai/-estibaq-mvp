import copy
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import datetime,timedelta,timezone
from pathlib import Path

from quality_lab.core_membership import Membership
from quality_lab.core_pilot_access import PilotEntry,PilotGrant,PilotBatch,plan_binding
from quality_lab.core_pilot_demo import fixture
from quality_lab.core_pilot_store import PilotStore,PilotConfig,empty_checkpoint
from quality_lab.core_pilot_handoff import LocalHandoff


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.db_dir=root/"db";self.db_dir.mkdir()
        self.external=root/"outside";self.external.mkdir()
        self.path=self.db_dir/"pilot.sqlite"
        self.key=b"x"*32
        self.store=PilotStore(self.path,self.key,"demo-store")
        self.journal=LocalHandoff(self.external)
        self.journal.initialize(empty_checkpoint())
        p,c,s,end=fixture("retail")
        self.now=datetime.combine(end,datetime.min.time(),timezone.utc)
        self.entry=PilotEntry("demo-retail",1,p)
        self.member=Membership("synthetic-alice",p.scope.tenant,frozenset({"analyst"}),
                               self.now+timedelta(days=1))
        self.grant=PilotGrant(self.member.principal,self.entry.pilot_id,
                             plan_binding(self.entry),self.now-timedelta(days=1),
                             self.now+timedelta(days=1))
        self.config=PilotConfig((self.member,),(self.entry,),(self.grant,))
        self.batch=PilotBatch(tuple(c),tuple(s))
        self.head=self.store.configure(empty_checkpoint(),self.config,roles={"pilot_admin"},
                                       handoff_sink=self.journal.stage)
        self.journal.settle(self.store)
        self.reads=[]

    def reader(self,entry):
        self.reads.append(entry)
        return self.batch

    def run_pilot(self,**changes):
        args=dict(checkpoint=self.journal.checkpoint(),principal=self.member.principal,
                  pilot_id=self.entry.pilot_id,now=self.now,read_aggregates=self.reader,
                  handoff_sink=self.journal.stage)
        args.update(changes)
        return self.store.run(**args)

    def configure(self,config,**changes):
        args=dict(checkpoint=self.journal.checkpoint(),config=config,
                  roles={"pilot_admin"},handoff_sink=self.journal.stage)
        args.update(changes)
        return self.store.configure(**args)

    def test_normal_committed_handoff(self):
        r=self.run_pilot()
        self.assertEqual(r.outcome,"completed")
        self.assertEqual(self.journal.checkpoint(),self.head)
        t=self.journal.pending()
        self.assertEqual(set(t["body"]),{"version","base","next","operation"})
        self.assertNotIn("synthetic-alice",str(t))
        self.assertNotIn("1260",str(t))
        rec=self.journal.settle(self.store)
        self.assertEqual(rec.status,"committed")
        self.assertEqual(rec.checkpoint,r.checkpoint)
        self.assertTrue(self.store.verify(self.journal.checkpoint()))
        self.assertFalse(self.journal.pending_path.exists())
        self.assertEqual(len(self.reads),1)

    def test_denied_access_has_recoverable_audit(self):
        r=self.run_pilot(principal="synthetic-unknown")
        self.assertEqual(r.outcome,"denied")
        self.assertIsNone(r.result)
        self.assertEqual(self.journal.settle(self.store).checkpoint,r.checkpoint)
        self.assertFalse(self.reads)

    def test_provider_error_has_recoverable_audit(self):
        def bad(entry):
            raise ValueError("private provider text")
        r=self.run_pilot(read_aggregates=bad)
        self.assertEqual(r.outcome,"error")
        self.assertIsNone(r.result)
        self.assertNotIn("private provider text",str(self.journal.pending()))
        self.assertEqual(self.journal.settle(self.store).checkpoint,r.checkpoint)

    def test_configuration_revocation_handoff(self):
        h=self.configure(replace(self.config,grants=(replace(self.grant,revoked=True),)))
        self.assertEqual(self.journal.settle(self.store).checkpoint,h)
        r=self.run_pilot()
        self.assertEqual(r.outcome,"denied")
        self.assertFalse(self.reads)

    def test_sink_failure_after_persist_rolls_back(self):
        def failed(t):
            self.journal.stage(t)
            raise OSError("simulated after staging")
        with self.assertRaises(OSError):
            self.run_pilot(handoff_sink=failed)
        self.assertTrue(self.store.verify(self.head))
        self.assertTrue(self.journal.pending_path.exists())
        rec=self.journal.settle(self.store)
        self.assertEqual((rec.status,rec.checkpoint),("not_committed",self.head))
        self.assertFalse(self.journal.pending_path.exists())

    def test_existing_pending_never_overwritten(self):
        def failed(t):
            self.journal.stage(t)
            raise OSError("simulated")
        with self.assertRaises(OSError):
            self.run_pilot(handoff_sink=failed)
        t=self.journal.pending()
        with self.assertRaises(FileExistsError):
            self.configure(self.config)
        self.assertEqual(self.journal.pending(),t)
        self.assertTrue(self.store.verify(self.head))
        self.assertEqual(self.journal.settle(self.store).status,"not_committed")

    def test_post_checkpoint_pre_cleanup_retry(self):
        r=self.run_pilot()
        t=self.journal.pending()
        # Simulate a process stopped after durable head publication but before unlink.
        self.journal._write(self.journal.head_path,list(r.checkpoint),exclusive=False)
        restored=LocalHandoff(self.external)
        self.assertEqual(restored.pending(),t)
        self.assertEqual(restored.settle(self.store).status,"committed")
        self.assertEqual(restored.checkpoint(),r.checkpoint)
        self.assertFalse(restored.pending_path.exists())

    def test_wrong_store_or_tampered_ticket_rejected(self):
        self.run_pilot()
        t=self.journal.pending()
        other=PilotStore(self.path,self.key,"demo-other")
        with self.assertRaises(ValueError):
            other.recover_handoff(self.head,t)
        wrongkey=PilotStore(self.path,b"y"*32,"demo-store")
        with self.assertRaises(ValueError):
            wrongkey.recover_handoff(self.head,t)
        for corrupt in ({"body":t["body"],"mac":"0"*64},
                        {**t,"extra":True},
                        {**t,"body":{**t["body"],"operation":"configure"}},
                        {**t,"body":{**t["body"],"next":[0,"0"*64]}}):
            with self.assertRaises(ValueError):
                self.store.recover_handoff(self.head,corrupt)

    def test_unrelated_trusted_head_cannot_accept_ticket(self):
        self.run_pilot()
        with self.assertRaises(ValueError):
            self.store.recover_handoff(empty_checkpoint(),self.journal.pending())

    def test_divergent_head_not_adopted(self):
        def failed(t):
            self.journal.stage(t)
            raise OSError("simulated")
        with self.assertRaises(OSError):
            self.run_pilot(handoff_sink=failed)
        # Another trusted operator erroneously bypasses pending protocol.
        from_other=self.store.configure(self.head,self.config,roles={"pilot_admin"})
        self.assertTrue(self.store.verify(from_other))
        with self.assertRaises(ValueError):
            self.journal.settle(self.store)
        self.assertEqual(self.journal.checkpoint(),self.head)
        self.assertTrue(self.journal.pending_path.exists())

    def test_advanced_head_cannot_be_adopted(self):
        r=self.run_pilot()
        newer=self.store.configure(r.checkpoint,self.config,roles={"pilot_admin"})
        self.assertTrue(self.store.verify(newer))
        with self.assertRaises(ValueError):
            self.journal.settle(self.store)
        self.assertTrue(self.journal.pending_path.exists())

    def test_rollback_after_head_confirmation_detected(self):
        r=self.run_pilot()
        self.journal._write(self.journal.head_path,list(r.checkpoint),exclusive=False)
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("DELETE FROM pilot_events_v1 WHERE seq>1")
        with self.assertRaises(ValueError):
            self.journal.settle(self.store)
        self.assertTrue(self.journal.pending_path.exists())

    def test_external_head_missing_or_pending_corrupt_fails_closed(self):
        self.run_pilot()
        saved=self.journal.head_path.read_bytes()
        self.journal.head_path.unlink()
        with self.assertRaises(FileNotFoundError):
            self.journal.settle(self.store)
        with self.assertRaises(ValueError):
            self.journal.initialize(self.head)
        self.journal.head_path.write_bytes(saved)
        self.journal.pending_path.write_bytes(b'{"incomplete"')
        with self.assertRaises(ValueError):
            self.journal.settle(self.store)
        self.assertTrue(self.journal.pending_path.exists())

    def test_stage_different_external_base_rejected(self):
        self.journal._write(self.journal.head_path,list(empty_checkpoint()),exclusive=False)
        with self.assertRaises(ValueError):
            self.run_pilot(checkpoint=self.head)
        self.assertTrue(self.store.verify(self.head))
        self.assertFalse(self.journal.pending_path.exists())

    def child(self,when):
        script="""
import os,sys,json
from datetime import datetime
from quality_lab.core_pilot_store import PilotStore
from quality_lab.core_pilot_handoff import LocalHandoff
from quality_lab.core_pilot_access import PilotBatch
from quality_lab.core_pilot_demo import fixture
s=PilotStore(sys.argv[1],b'x'*32,'demo-store')
j=LocalHandoff(sys.argv[2])
p,c,r,_=fixture('retail')
def sink(ticket):
    j.stage(ticket)
    if sys.argv[4]=='before': os._exit(75)
s.run(j.checkpoint(),'synthetic-alice','demo-retail',datetime.fromisoformat(sys.argv[3]),
      read_aggregates=lambda e:PilotBatch(tuple(c),tuple(r)),handoff_sink=sink)
os._exit(76)
"""
        return subprocess.run([sys.executable,"-c",script,str(self.path),str(self.external),
                               self.now.isoformat(),when],check=False,timeout=15)

    def test_actual_exit_after_fsync_before_db_commit(self):
        self.assertEqual(self.child("before").returncode,75)
        self.store=PilotStore(self.path,self.key,"demo-store")
        self.journal=LocalHandoff(self.external)
        self.assertTrue(self.journal.pending_path.exists())
        rec=self.journal.settle(self.store)
        self.assertEqual((rec.status,rec.checkpoint),("not_committed",self.head))
        self.assertTrue(self.store.verify(self.head))
        self.assertFalse(self.reads)

    def test_actual_exit_after_db_commit_before_head_handoff(self):
        self.assertEqual(self.child("after").returncode,76)
        self.store=PilotStore(self.path,self.key,"demo-store")
        self.journal=LocalHandoff(self.external)
        self.assertFalse(self.store.verify(self.head))
        self.assertTrue(self.journal.pending_path.exists())
        rec=self.journal.settle(self.store)
        self.assertEqual(rec.status,"committed")
        self.assertEqual(rec.checkpoint[0],self.head[0]+3)
        self.assertTrue(self.store.verify(rec.checkpoint))
        self.assertFalse(self.reads)
        self.assertFalse(self.journal.pending_path.exists())


if __name__=="__main__":
    unittest.main()
