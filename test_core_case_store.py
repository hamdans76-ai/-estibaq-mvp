import json
import sqlite3
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import date,timedelta
from pathlib import Path
from secrets import token_bytes
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

from quality_lab.core_alert_demo import example
from quality_lab.core_case_demo import _time,followup_fixture
from quality_lab.core_case_store import CaseStore,empty_checkpoint
from quality_lab.core_case_store_demo import run_persistence_demo
from quality_lab.service_quality import Scope

D=date(2026,12,2)
AN=dict(tenant="demo",roles={"analyst"},actor="analyst")
OWNER=dict(tenant="demo",roles={"case_owner"},actor="owner")
VER=dict(tenant="demo",roles={"analyst","case_verifier"},actor="verifier")


class CaseStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"cases.sqlite"
        self.key=token_bytes(32)
        self.store=CaseStore(self.path,self.key)
        self.l,self.r,self.scope=example(D)
        self.identity=(self.scope,"case-1","delivery_delay")
        self.head=self.store.apply(*self.identity,empty_checkpoint(),"open",self.l,self.r,D,now=_time(D,9),**AN)

    def ack(self):
        self.head=self.store.apply(*self.identity,self.head,"acknowledge",now=_time(D,11),**AN)

    def summary(self,store=None):
        return (store or self.store).summary(*self.identity,self.head,**AN)

    def raw(self,query,params=()):
        with closing(sqlite3.connect(self.path)) as db,db:
            return db.execute(query,params).fetchall()

    def test_demo_roundtrip(self):
        s=run_persistence_demo(D+timedelta(days=20))
        self.assertEqual((s["restored"],s["before"],s["after"],s["final"]), (True,"needs_followup","needs_followup","reviewed_closed"))
        self.assertEqual((s["events"],s["completed_cycles"],s["rate"]),(9,2,4.29))

    def test_reopen_and_continue(self):
        old=self.summary()
        self.store=CaseStore(self.path,self.key)
        self.assertEqual(old,self.summary())
        self.ack()
        self.assertEqual(self.summary(CaseStore(self.path,self.key))["state"],"acknowledged")

    def test_separate_python_process(self):
        # Synthetic test key and external head via stdin, never in argv or DB.
        code="""import json, sys
from quality_lab.core_case_store import CaseStore
from quality_lab.service_quality import Scope
x=json.load(sys.stdin)
s=CaseStore(x["path"],bytes.fromhex(x["key"])).summary(
    Scope("demo","delivery","support"),"case-1","delivery_delay",tuple(x["head"]),
    tenant="demo",roles={"analyst"},actor="analyst")
print(json.dumps(s))"""
        c=subprocess.run([sys.executable,"-c",code],input=json.dumps(dict(path=str(self.path),key=self.key.hex(),head=self.head)),capture_output=True,text=True,check=True,timeout=10)
        self.assertEqual(json.loads(c.stdout),self.summary())

    def test_other_tenant_same_case_id_independent(self):
        foreign=Scope("other",self.scope.service,self.scope.channel)
        l=[replace(x,scope=foreign) for x in self.l]
        r=[dict(x,scope=foreign,tenant="other") for x in self.r]
        auth=dict(AN,tenant="other")
        ident=(foreign,"case-1","delivery_delay")
        foreign_head=self.store.apply(*ident,empty_checkpoint(),"open",l,r,D,now=_time(D,9),**auth)
        self.ack()
        self.assertEqual(self.store.summary(*ident,foreign_head,**auth)["state"],"detected")
        self.assertEqual(self.summary()["state"],"acknowledged")
        self.assertNotEqual(foreign_head,self.head)

    def test_exact_service_and_channel(self):
        for scope in (replace(self.scope,service="other-service"),replace(self.scope,channel="other-channel")):
            with self.assertRaisesRegex(ValueError,"checkpoint"):
                self.store.summary(scope,"case-1","delivery_delay",self.head,**AN)

    def test_tenant_denied_before_read(self):
        with patch.object(CaseStore,"_load") as load:
            with self.assertRaises(PermissionError):
                self.store.summary(*self.identity,self.head,**dict(AN,tenant="other"))
            with self.assertRaises(PermissionError):
                self.store.apply(*self.identity,self.head,"acknowledge",now=_time(D,11),**dict(AN,tenant="other"))
            load.assert_not_called()

    def test_role_denied_before_read(self):
        with patch.object(CaseStore,"_load") as load:
            with self.assertRaises(PermissionError):
                self.store.summary(*self.identity,self.head,**dict(AN,roles={"viewer"}))
            with self.assertRaises(PermissionError):
                self.store.apply(*self.identity,self.head,"measure",None,None,now=_time(D,11),**dict(AN,roles={"case_verifier"}))
            load.assert_not_called()

    def test_no_arbitrary_method_dispatch(self):
        for name in ("_append","summary","checkpoint","__dict__","delete"):
            with self.assertRaisesRegex(ValueError,"unsupported"):
                self.store.apply(*self.identity,self.head,name,now=_time(D,11),**AN)

    def test_stale_writer_and_reader(self):
        old=self.head
        self.ack()
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.store.apply(*self.identity,old,"acknowledge",now=_time(D,11),**AN)
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.store.summary(*self.identity,old,**AN)
        self.assertEqual(self.summary()["state"],"acknowledged")

    def test_empty_head_cannot_overwrite(self):
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.store.apply(*self.identity,empty_checkpoint(),"open",self.l,self.r,D,now=_time(D,9),**AN)

    def test_missing_db_not_reconstructed_from_head(self):
        missing=CaseStore(Path(self.tmp.name)/"missing.sqlite",self.key)
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.summary(missing)

    def test_wrong_key(self):
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.summary(CaseStore(self.path,token_bytes(32)))

    def test_invalid_checkpoint_shapes(self):
        for cp in (None,[1,"0"*64],(True,"0"*64),(0,"a"*64),(1,"x"*64),(1001,"0"*64)):
            with self.assertRaisesRegex(ValueError,"invalid trusted"):
                self.store.summary(*self.identity,cp,**AN)

    def test_tamper_valid_json(self):
        raw=self.raw("SELECT entry FROM case_events_v1 WHERE seq=1")[0][0]
        entry=json.loads(raw)
        entry["event"]["baseline_records"]=999
        self.raw("UPDATE case_events_v1 SET entry=? WHERE seq=1",(json.dumps(entry),))
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.summary()

    def test_corrupt_json(self):
        self.raw("UPDATE case_events_v1 SET entry=?",("{",))
        with self.assertRaisesRegex(ValueError,"stored case event"):
            self.summary()

    def test_truncate_suffix(self):
        self.ack()
        self.raw("DELETE FROM case_events_v1 WHERE seq=2")
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.summary()

    def test_sequence_gap(self):
        self.ack()
        self.raw("DELETE FROM case_events_v1 WHERE seq=1")
        with self.assertRaisesRegex(ValueError,"stored case event"):
            self.summary()

    def test_cross_case_copy_with_valid_other_head(self):
        self.raw("""INSERT INTO case_events_v1
            SELECT tenant,service,channel,'case-2',seq,entry FROM case_events_v1""")
        with self.assertRaisesRegex(ValueError,"context mismatch"):
            self.store.summary(self.scope,"case-2","delivery_delay",self.head,**AN)

    def test_category_taxonomy_bound(self):
        with self.assertRaisesRegex(ValueError,"context mismatch"):
            self.store.summary(*self.identity,self.head,**AN,categories={"delivery_delay","billing"})

    def test_failed_transition_leaves_head_unchanged(self):
        with self.assertRaisesRegex(ValueError,"transition"):
            self.store.apply(*self.identity,self.head,"implement","ref",now=_time(D,11),**OWNER)
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1"),[(1,)])
        self.assertEqual(self.summary()["state"],"detected")

    def test_insert_error_rollback(self):
        self.raw("""CREATE TRIGGER deny_append BEFORE INSERT ON case_events_v1
            WHEN NEW.seq=2 BEGIN SELECT RAISE(ABORT,'test rollback'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.ack()
        self.assertEqual(self.summary()["state"],"detected")
        self.raw("DROP TRIGGER deny_append")
        self.ack()
        self.assertEqual(self.summary()["state"],"acknowledged")

    def test_concurrent_same_head_one_success(self):
        barrier=Barrier(2)
        cp=self.head
        def attempt():
            store=CaseStore(self.path,self.key)
            barrier.wait(timeout=5)
            try:
                return store.apply(*self.identity,cp,"acknowledge",now=_time(D,11),**AN)
            except ValueError:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:attempt(),range(2)))
        self.assertEqual(sum(x is not None for x in results),1)
        self.head=next(x for x in results if x is not None)
        self.assertEqual(self.summary()["state"],"acknowledged")
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1"),[(2,)])

    def test_sql_metacharacters_remain_data(self):
        ident=(self.scope,"case' OR 1=1 --","delivery_delay")
        cp=self.store.apply(*ident,empty_checkpoint(),"open",self.l,self.r,D,now=_time(D,9),**AN)
        self.assertEqual(self.store.summary(*ident,cp,**AN)["state"],"detected")
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1"),[(2,)])

    def test_measurement_blocked_persists_and_can_retry(self):
        self.ack()
        self.head=self.store.apply(*self.identity,self.head,"assign","owner","action",now=_time(D,13),**AN)
        self.head=self.store.apply(*self.identity,self.head,"implement","implementation",now=_time(D+timedelta(days=1),13),**OWNER)
        l,r,end=followup_fixture(D,kind="missing")
        self.head=self.store.apply(*self.identity,self.head,"measure",l,r,now=_time(end,9),**VER)
        self.store=CaseStore(self.path,self.key)
        self.assertEqual(self.summary()["cycles"][0]["blocked_measurements"],1)
        l,r,end=followup_fixture(D)
        self.head=self.store.apply(*self.identity,self.head,"measure",l,r,now=_time(end,10),**VER)
        self.assertEqual(self.summary()["state"],"measured")
