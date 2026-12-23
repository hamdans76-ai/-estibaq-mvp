import hashlib
import json
import os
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
from quality_lab.core_pilot_restore import (
    backup_store,verify_backup,restore_backup,rehearse_migration,verify_clone,SimulatedMigrationFailure,
)
from quality_lab.core_pilot_restore_demo import drill


class RestoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.source=self.root/"source.sqlite"
        self.key=b"r"*32
        self.store=PilotStore(self.source,self.key,"demo-restore")
        p,c,s,end=fixture("retail")
        self.now=datetime.combine(end,datetime.min.time(),timezone.utc)
        self.entry=PilotEntry("demo-retail",1,p)
        self.member=Membership("synthetic-operator",p.scope.tenant,frozenset({"analyst"}),
                               self.now+timedelta(days=1))
        self.grant=PilotGrant(self.member.principal,self.entry.pilot_id,plan_binding(self.entry),
                              self.now-timedelta(days=1),self.now+timedelta(days=1))
        self.config=PilotConfig((self.member,),(self.entry,),(self.grant,))
        self.batch=PilotBatch(tuple(c),tuple(s))
        h=self.store.configure(empty_checkpoint(),self.config,roles={"pilot_admin"})
        r=self.store.run(h,self.member.principal,self.entry.pilot_id,self.now,
                         read_aggregates=lambda _:self.batch)
        self.head=r.checkpoint
        self.bundle=self.root/"backup"
        self.receipt=backup_store(self.store,self.head,self.bundle)
        self.target=self.root/"restored.sqlite"

    def restore(self,**kw):
        args=dict(store=self.store,checkpoint=self.head,bundle=self.bundle,
                  pinned_manifest=self.receipt.manifest_sha256,target=self.target)
        args.update(kw)
        return restore_backup(**args)

    def test_backup_and_restore_exact_head_and_bytes(self):
        m=verify_backup(self.store,self.head,self.bundle,self.receipt.manifest_sha256)
        r=self.restore()
        self.assertEqual(r.checkpoint,self.head)
        self.assertEqual(r.database_bytes,m["database_bytes"])
        self.assertTrue(verify_clone(self.store,self.head,self.target))
        self.assertTrue(self.store.verify(self.head))
        self.assertEqual(self.target.read_bytes(),(self.bundle/"pilot.sqlite").read_bytes())
        self.assertEqual(self.target.stat().st_mode&0o777,0o600)

    def test_restore_rejects_existing_target_and_original(self):
        self.target.write_bytes(b"do not overwrite")
        with self.assertRaises(FileExistsError):
            self.restore()
        self.assertEqual(self.target.read_bytes(),b"do not overwrite")
        before=self.source.read_bytes()
        with self.assertRaises(ValueError):
            self.restore(target=self.source)
        self.assertEqual(self.source.read_bytes(),before)

    def test_backup_bundle_cannot_be_overwritten(self):
        before=(self.bundle/"manifest.json").read_bytes()
        with self.assertRaises(FileExistsError):
            backup_store(self.store,self.head,self.bundle)
        self.assertEqual((self.bundle/"manifest.json").read_bytes(),before)

    def test_old_backup_rejected_when_trusted_head_advanced(self):
        newer=self.store.configure(self.head,self.config,roles={"pilot_admin"})
        with self.assertRaises(ValueError):
            self.restore(checkpoint=newer)
        self.assertFalse(self.target.exists())

    def test_stale_source_head_not_backed_up(self):
        with self.assertRaises(ValueError):
            backup_store(self.store,empty_checkpoint(),self.root/"stale")
        self.assertFalse((self.root/"stale").exists())

    def test_wrong_pin_and_corrupt_database(self):
        with self.assertRaises(ValueError):
            self.restore(pinned_manifest="0"*64)
        db=self.bundle/"pilot.sqlite"
        with db.open("r+b") as out:
            out.seek(50);out.write(b"x")
        with self.assertRaises(ValueError):
            self.restore()
        self.assertFalse(self.target.exists())

    def test_tampered_manifest_even_rehashed_fails_mac(self):
        file=self.bundle/"manifest.json"
        data=json.loads(file.read_bytes())
        data["body"]["database_bytes"]+=1
        raw=json.dumps(data,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
        file.write_bytes(raw)
        with self.assertRaises(ValueError):
            self.restore(pinned_manifest=hashlib.sha256(raw).hexdigest())

    def test_wrong_store_or_key_not_accepted(self):
        for key,name in ((b"z"*32,"demo-restore"),(self.key,"demo-other")):
            other=PilotStore(self.source,key,name)
            with self.assertRaises(ValueError):
                self.restore(store=other)
        self.assertFalse(self.target.exists())

    def test_incomplete_or_extra_bundle_rejected(self):
        (self.bundle/"extra").write_text("unexpected")
        with self.assertRaises(ValueError):
            self.restore()
        (self.bundle/"extra").unlink()
        (self.bundle/"manifest.json").unlink()
        with self.assertRaises(ValueError):
            self.restore()

    def test_symlink_bundle_file_rejected(self):
        file=self.bundle/"pilot.sqlite"
        file.unlink();file.symlink_to(self.source)
        with self.assertRaises(ValueError):
            self.restore()

    def test_unrelated_schema_never_copied(self):
        with closing(sqlite3.connect(self.source)) as db,db:
            db.execute("CREATE TABLE unrelated (body TEXT)")
        with self.assertRaises(ValueError):
            backup_store(self.store,self.head,self.root/"wrong-schema")
        self.assertFalse((self.root/"wrong-schema").exists())

    def test_wal_source_online_backup_is_standalone(self):
        with closing(sqlite3.connect(self.source)) as db,db:
            self.assertEqual(db.execute("PRAGMA journal_mode=WAL").fetchone()[0],"wal")
        h=self.store.configure(self.head,self.config,roles={"pilot_admin"})
        path=self.root/"wal-backup"
        b=backup_store(self.store,h,path)
        self.assertEqual({p.name for p in path.iterdir()},{"pilot.sqlite","manifest.json"})
        target=self.root/"wal-restored.sqlite"
        restore_backup(self.store,h,path,b.manifest_sha256,target)
        self.assertTrue(verify_clone(self.store,h,target))

    def test_migration_failure_rolls_back_ddl_and_version(self):
        self.restore()
        with self.assertRaises(SimulatedMigrationFailure):
            rehearse_migration(self.store,self.head,self.target,simulate_failure=True)
        self.assertTrue(verify_clone(self.store,self.head,self.target))
        with closing(sqlite3.connect(self.target)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],0)
            self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='pilot_event_kind_v2'").fetchone())

    def test_migration_success_and_rollback_to_separate_clone(self):
        self.restore()
        self.assertGreaterEqual(rehearse_migration(self.store,self.head,self.target),0)
        self.assertTrue(verify_clone(self.store,self.head,self.target,migrated=True))
        rollback=self.root/"rollback.sqlite"
        self.restore(target=rollback)
        self.assertTrue(verify_clone(self.store,self.head,rollback))
        self.assertTrue(self.store.verify(self.head))

    def test_migrated_clone_accepts_forward_compatible_writes(self):
        self.restore()
        rehearse_migration(self.store,self.head,self.target)
        clone_store=PilotStore(self.target,self.key,"demo-restore")
        r=clone_store.run(self.head,self.member.principal,self.entry.pilot_id,self.now,
                          read_aggregates=lambda _:self.batch)
        self.assertEqual(r.outcome,"completed")
        self.assertTrue(verify_clone(self.store,r.checkpoint,self.target,migrated=True))
        with self.assertRaises(ValueError):
            self.restore(checkpoint=r.checkpoint,target=self.root/"rollback-old.sqlite")

    def test_migration_rejects_source_and_hardlink_alias(self):
        with self.assertRaises(ValueError):
            rehearse_migration(self.store,self.head,self.source)
        alias=self.root/"alias.sqlite";os.link(self.source,alias)
        with self.assertRaises(ValueError):
            rehearse_migration(self.store,self.head,alias)
        self.assertTrue(self.store.verify(self.head))

    def test_actual_subprocess_exit_during_schema_transaction(self):
        self.restore()
        script="""
import os,sqlite3,sys
db=sqlite3.connect(sys.argv[1])
db.execute('BEGIN IMMEDIATE')
db.execute("CREATE INDEX pilot_event_kind_v2 ON pilot_events_v1(json_extract(entry,'$.event.kind'))")
db.execute('PRAGMA user_version=2')
os._exit(79)
"""
        cp=subprocess.run([sys.executable,"-c",script,str(self.target)],check=False,timeout=15)
        self.assertEqual(cp.returncode,79)
        self.assertTrue(verify_clone(self.store,self.head,self.target))

    def test_restored_authorization_can_revoke_in_new_scope(self):
        self.restore()
        restored=PilotStore(self.target,self.key,"demo-restore")
        h=restored.configure(self.head,replace(self.config,grants=(replace(self.grant,revoked=True),)),
                             roles={"pilot_admin"})
        reads=[]
        out=restored.run(h,self.member.principal,self.entry.pilot_id,self.now,
                         read_aggregates=lambda _:reads.append(True))
        self.assertEqual(out.outcome,"denied")
        self.assertFalse(reads)
        self.assertTrue(self.store.verify(self.head))

    def test_drill_reports_measured_only_not_production(self):
        r=drill(10)
        self.assertEqual(r["journal_events_before"],31)
        self.assertEqual(r["journal_events_restored"],31)
        for name in ("migration_failure_rolled_back","migration_verified","migrated_forward_read_verified",
                     "revocation_denied_after_restore","source_unchanged","synthetic"):
            self.assertTrue(r[name])
        self.assertEqual(r["verified_event_loss"],0)
        self.assertFalse(r["production_recovery_certified"])
        for name in ("backup_ms","restore_ms","migration_ms","rollback_restore_ms"):
            self.assertGreaterEqual(r[name],0)


if __name__=="__main__":
    unittest.main()
