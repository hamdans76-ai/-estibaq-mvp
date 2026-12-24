"""Local crash/recovery drills with synthetic routes, no production or real secrets."""
from dataclasses import replace
from datetime import timedelta
from secrets import token_bytes
from tempfile import TemporaryDirectory
from threading import Event, Thread
from pathlib import Path
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

from quality_lab.core_review_gateway import ReviewRoute, initialize_review_policies, recover_review_policies
from quality_lab.core_review_recovery import RecoverableRouteStore
from test_core_gradual_integration import fixture_cases
from test_core_scoped_pipeline import OWN, SIBLING
import test_core_review_policy_store as fixtures


class RecoveryTests(unittest.TestCase):
    gateway=fixtures.PolicyStoreTests.gateway
    http=fixtures.PolicyStoreTests.http

    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.policy_dir=root/"policy"
        self.anchor_dir=root/"checkpoint"
        self.policy_dir.mkdir()
        self.anchor_dir.mkdir()
        self.key=token_bytes(32)
        self.anchor_key=token_bytes(32)
        self.store=self.fresh()
        self.reads=[]
        self.events=[]
        self.on_read=lambda:None
        def provider(scope,roles):
            self.reads.append(scope)
            self.on_read()
            return dict(fixture_cases())["single_legacy_high"]
        self.routes=(ReviewRoute("own",OWN,provider),ReviewRoute("sibling",SIBLING,provider))
        self.pin=initialize_review_policies(self.store,self.routes)

    def fresh(self):
        return RecoverableRouteStore(self.policy_dir,self.key,self.anchor_dir,self.anchor_key)

    def recover(self,store=None,**kwargs):
        return recover_review_policies(self.fresh() if store is None else store,self.routes,**kwargs)

    def crash(self,g,phase):
        # Separate interpreter exits immediately (no Python cleanup/finalize).
        script="""import json,os,sys
from quality_lab.core_review_recovery import RecoverableRouteStore
d=json.load(sys.stdin)
s=RecoverableRouteStore(d['policy'],bytes.fromhex(d['key']),d['anchor'],bytes.fromhex(d['anchor_key']))
original=s._write
def stop(raw,exclusive):
    if d['phase']=='after':
        original(raw,exclusive)
    os._exit(71)
s._write=stop
s.commit(d['pin'],d['binding'],'own',1,'legacy_view')
"""
        result=subprocess.run([sys.executable,"-c",script],input=json.dumps(dict(
            policy=str(self.policy_dir),anchor=str(self.anchor_dir),key=self.key.hex(),
            anchor_key=self.anchor_key.hex(),pin=self.pin,binding=g._binding,phase=phase)),
            capture_output=True,text=True,timeout=15)
        self.assertEqual(result.returncode,71)

    def test_normal_switch_and_revision_preserved_on_restart(self):
        g,t=self.gateway(self.pin)
        self.assertEqual(self.http(g,t)[1]["route_revision"],1)
        g.configure_route("own",expected_revision=1,mode="legacy_view")
        p=self.recover()
        self.assertEqual(p,g.policy_checkpoint())
        restarted,t2=self.gateway(p,self.fresh())
        status,report=self.http(restarted,t2)
        self.assertEqual((status,report["review_mode"],report["route_revision"]),(200,"legacy_view",2))
        restarted.configure_route("own",expected_revision=2,mode="parallel")
        last,t3=self.gateway(self.recover(),self.fresh())
        self.assertEqual(self.http(last,t3)[1]["route_revision"],3)

    def test_actual_process_exit_before_policy_replace_aborts_prepared(self):
        g,t=self.gateway(self.pin)
        self.crash(g,"before")
        self.assertEqual(self.http(g,t),(503,{"error":"review_unavailable"}))
        self.assertEqual(self.reads,[])
        self.assertEqual(self.recover(),self.pin)
        next_g,t2=self.gateway(self.pin,self.fresh())
        self.assertEqual(self.http(next_g,t2)[1]["route_revision"],1)
        next_g.configure_route("own",expected_revision=1,mode="legacy_view")
        self.assertNotEqual(self.recover(),self.pin)

    def test_actual_process_exit_after_policy_replace_finalizes_prepared(self):
        g,t=self.gateway(self.pin)
        self.crash(g,"after")
        self.assertEqual(self.http(g,t),(503,{"error":"review_unavailable"}))
        self.assertEqual(self.reads,[])
        p=self.recover()
        self.assertNotEqual(p,self.pin)
        next_g,t2=self.gateway(p,self.fresh())
        status,report=self.http(next_g,t2)
        self.assertEqual((status,report["review_mode"],report["route_revision"]),(200,"legacy_view",2))
        self.assertEqual(self.recover(),p)
        with self.assertRaises(ValueError):
            self.gateway(self.pin,self.fresh())

    def test_failed_return_after_finalize_recovers_latest(self):
        g,t=self.gateway(self.pin)
        original=self.store._write_checkpoint
        def lost(binding,current,pending,exclusive=False):
            original(binding,current,pending,exclusive)
            if pending is None:
                raise OSError("simulated loss after finalize")
        with patch.object(self.store,"_write_checkpoint",side_effect=lost):
            with self.assertRaises(OSError):
                g.configure_route("own",expected_revision=1,mode="legacy_view")
        self.assertEqual(self.http(g,t),(503,{"error":"review_unavailable"}))
        ng,nt=self.gateway(self.recover(),self.fresh())
        self.assertEqual(self.http(ng,nt)[1]["route_revision"],2)

    def test_explicit_missing_file_restore_only_from_settled_checkpoint(self):
        g,t=self.gateway(self.pin)
        g.configure_route("own",expected_revision=1,mode="legacy_view")
        self.store.path.unlink()
        self.assertEqual(self.http(g,t),(503,{"error":"review_unavailable"}))
        with self.assertRaises(FileNotFoundError):
            self.recover()
        p=self.recover(restore_missing=True)
        self.assertEqual(p,g.policy_checkpoint())
        ng,nt=self.gateway(p,self.fresh())
        self.assertEqual(self.http(ng,nt)[1]["review_mode"],"legacy_view")

    def test_pending_missing_policy_never_guesses(self):
        g,t=self.gateway(self.pin)
        self.crash(g,"after")
        self.store.path.unlink()
        before=self.store.checkpoint_path.read_bytes()
        with self.assertRaises(FileNotFoundError):
            self.recover()
        with self.assertRaises(ValueError):
            self.recover(restore_missing=True)
        self.assertFalse(self.store.path.exists())
        self.assertEqual(self.store.checkpoint_path.read_bytes(),before)

    def test_tampered_policy_not_overwritten_by_recovery(self):
        self.store.path.write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            self.recover(restore_missing=True)
        self.assertEqual(self.store.path.read_bytes(),b"tampered")

    def test_tampered_anchor_rejected_even_when_policy_authentic(self):
        g,t=self.gateway(self.pin)
        state=json.loads(self.store.checkpoint_path.read_bytes())
        state["body"]["current"]["own"]=["legacy_view",2]
        self.store.checkpoint_path.write_text(json.dumps(state))
        with self.assertRaises(ValueError):
            self.recover()
        self.assertEqual(self.http(g,t),(503,{"error":"review_unavailable"}))
        self.assertEqual(self.reads,[])

    def test_wrong_key_scope_and_directory_not_accepted(self):
        with self.assertRaises(ValueError):
            self.recover(RecoverableRouteStore(self.policy_dir,self.key,self.anchor_dir,token_bytes(32)))
        with self.assertRaises(ValueError):
            self.recover(RecoverableRouteStore(self.policy_dir,token_bytes(32),self.anchor_dir,self.anchor_key))
        with self.assertRaises(ValueError):
            recover_review_policies(self.store,(replace(self.routes[0],scope=SIBLING),self.routes[1]))
        for directory,key in ((self.policy_dir,self.anchor_key),(self.anchor_dir,self.key)):
            with self.assertRaises(ValueError):
                RecoverableRouteStore(self.policy_dir,self.key,directory,key)

    def test_authentic_old_policy_or_anchor_alone_cannot_replay(self):
        g,t=self.gateway(self.pin)
        old_policy=self.store.path.read_bytes()
        old_anchor=self.store.checkpoint_path.read_bytes()
        g.configure_route("own",expected_revision=1,mode="legacy_view")
        current_policy=self.store.path.read_bytes()
        current_anchor=self.store.checkpoint_path.read_bytes()
        self.store.path.write_bytes(old_policy)
        with self.assertRaises(ValueError):
            self.recover()
        self.store.path.write_bytes(current_policy)
        self.store.checkpoint_path.write_bytes(old_anchor)
        with self.assertRaises(ValueError):
            self.recover()
        self.assertEqual(self.http(g,t),(503,{"error":"review_unavailable"}))
        self.store.checkpoint_path.write_bytes(current_anchor)
        self.assertEqual(self.http(g,t)[1]["route_revision"],2)

    def test_stale_writer_and_change_during_read_fail_closed(self):
        g,t=self.gateway(self.pin)
        writer,_=self.gateway(self.pin,self.fresh())
        self.on_read=lambda:writer.configure_route("own",expected_revision=1,mode="legacy_view")
        self.assertEqual(self.http(g,t),(503,{"error":"review_unavailable"}))
        self.assertEqual(self.reads,[OWN])
        self.assertFalse(any(e.get("outcome")=="delivered" for e in self.events))
        with self.assertRaises(ValueError):
            g.configure_route("own",expected_revision=1,mode="legacy_view")

    def test_cooperating_writer_cannot_commit_during_final_delivery(self):
        g,t=self.gateway(self.pin)
        writer,_=self.gateway(self.pin,self.fresh())
        sending=Event()
        allow_send=Event()
        writer_intent=Event()
        writer_done=Event()
        errors=[]
        def emit(report):
            sending.set()
            if not allow_send.wait(5):
                raise RuntimeError("test delivery timeout")
        def deliver():
            try:
                g.review(t,"own",emit=emit)
            except Exception as error:
                errors.append(error)
        def audit(event):
            if event.get("action")=="loopback_route_change":
                writer_intent.set()
        writer._audit=audit
        def transition():
            try:
                writer.configure_route("own",expected_revision=1,mode="legacy_view")
            except Exception as error:
                errors.append(error)
            finally:
                writer_done.set()
        reader=Thread(target=deliver,daemon=True)
        changer=Thread(target=transition,daemon=True)
        reader.start()
        try:
            self.assertTrue(sending.wait(3))
            changer.start()
            self.assertTrue(writer_intent.wait(3))
            self.assertFalse(writer_done.wait(.1))
        finally:
            allow_send.set()
            reader.join(5)
            if changer.ident is not None:
                changer.join(5)
        self.assertFalse(reader.is_alive())
        self.assertFalse(changer.is_alive())
        self.assertEqual(errors,[])
        self.assertTrue(writer_done.is_set())
        ng,nt=self.gateway(self.recover(),self.fresh())
        self.assertEqual(self.http(ng,nt)[1]["route_revision"],2)

    def test_missing_checkpoint_cannot_adopt_authentic_policy(self):
        g,t=self.gateway(self.pin)
        self.store.checkpoint_path.unlink()
        self.assertEqual(self.http(g,t),(503,{"error":"review_unavailable"}))
        with self.assertRaises(FileNotFoundError):
            self.recover(restore_missing=True)
        with self.assertRaises(FileExistsError):
            initialize_review_policies(self.fresh(),self.routes)
        self.assertEqual(self.reads,[])

    def test_provision_failure_requires_explicit_restore_and_no_overwrite(self):
        self.store.checkpoint_path.unlink()
        self.store.path.unlink()
        with patch.object(self.store,"_write",side_effect=OSError("injected provisioning crash")):
            with self.assertRaises(OSError):
                initialize_review_policies(self.store,self.routes)
        with self.assertRaises(FileExistsError):
            initialize_review_policies(self.fresh(),self.routes)
        with self.assertRaises(FileNotFoundError):
            self.recover()
        self.assertEqual(self.recover(restore_missing=True),self.pin)

    def test_symlinked_anchor_cannot_be_recovered(self):
        alt=self.anchor_dir/"alternate.json"
        alt.write_bytes(self.store.checkpoint_path.read_bytes())
        self.store.checkpoint_path.unlink()
        self.store.checkpoint_path.symlink_to(alt)
        with self.assertRaises(OSError):
            self.recover()


if __name__=="__main__":
    unittest.main()
