"""Durable review-view policy tests; local synthetic paths, no production."""
from dataclasses import replace
from datetime import timedelta
import hashlib
from http.client import HTTPConnection
import json
from pathlib import Path
from secrets import token_bytes
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from quality_lab.core_membership import Membership
from quality_lab.core_review_gateway import (ReviewGateway, ReviewRoute, Sessions,
    initialize_review_policies, loopback_server)
from quality_lab.core_review_policy_store import PinnedRouteStore
from quality_lab.core_scoped_pipeline import ScopeGrant
from test_core_gradual_integration import fixture_cases
from test_core_scoped_pipeline import NOW, OWN, PRINCIPAL, ROLE, SIBLING


class PolicyStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.key=token_bytes(32)
        self.store=PinnedRouteStore(self.tmp.name,self.key)
        self.reads=[]
        self.events=[]
        self.on_read=lambda:None
        def provider(scope,roles):
            self.reads.append(scope)
            self.on_read()
            return dict(fixture_cases())["single_legacy_high"]
        self.routes=(ReviewRoute("own",OWN,provider),ReviewRoute("sibling",SIBLING,provider))
        self.pin=initialize_review_policies(self.store,self.routes)

    def gateway(self,pin,store=None,routes=None):
        sessions=Sessions()
        token=sessions.issue(PRINCIPAL,NOW)
        members=(Membership(PRINCIPAL,OWN.tenant,ROLE,NOW+timedelta(days=1)),)
        grants=(ScopeGrant(PRINCIPAL,OWN,NOW-timedelta(days=1),NOW+timedelta(days=1)),)
        g=ReviewGateway(sessions=sessions,routes=self.routes if routes is None else routes,
            clock=lambda:NOW,authorization=lambda:(members,grants),audit_sink=self.events.append,
            audit_key=token_bytes(32),policy_store=self.store if store is None else store,policy_pin=pin)
        return g,token

    def http(self,g,token):
        with loopback_server(g) as server:
            worker=Thread(target=server.serve_forever,kwargs={"poll_interval":.01},daemon=True)
            worker.start()
            conn=HTTPConnection("127.0.0.1",server.server_port,timeout=4)
            try:
                conn.request("POST","/review",body='{"route":"own"}',
                             headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
                reply=conn.getresponse()
                return reply.status,json.loads(reply.read())
            finally:
                conn.close()
                server.shutdown()
                worker.join(4)

    def test_restart_preserves_legacy_and_monotonic_rollback(self):
        g,t=self.gateway(self.pin)
        self.assertEqual(self.http(g,t)[1]["review_mode"],"parallel")
        g.configure_route("own",expected_revision=1,mode="legacy_view")
        pin2=g.policy_checkpoint()
        restarted,t2=self.gateway(pin2,PinnedRouteStore(self.tmp.name,self.key))
        status,result=self.http(restarted,t2)
        self.assertEqual((status,result["review_mode"],result["route_revision"]),(200,"legacy_view",2))
        restarted.configure_route("own",expected_revision=2,mode="parallel")
        g3,t3=self.gateway(restarted.policy_checkpoint())
        status,result=self.http(g3,t3)
        self.assertEqual((status,result["review_mode"],result["route_revision"]),(200,"parallel",3))

    def test_separate_python_process_loads_state(self):
        g,_=self.gateway(self.pin)
        g.configure_route("own",expected_revision=1,mode="legacy_view")
        script="""import sys,json
from quality_lab.core_review_gateway import ReviewGateway,ReviewRoute,Sessions
from quality_lab.core_review_policy_store import PinnedRouteStore
from test_core_scoped_pipeline import NOW,OWN,SIBLING
d=json.load(sys.stdin)
p=lambda *args:None
g=ReviewGateway(sessions=Sessions(),routes=(ReviewRoute('own',OWN,p),ReviewRoute('sibling',SIBLING,p)),clock=lambda:NOW,authorization=p,audit_sink=p,audit_key=bytes(32),policy_store=PinnedRouteStore(d['directory'],bytes.fromhex(d['key'])),policy_pin=d['pin'])
print(g._policies['own'].mode,g._policies['own'].revision)
"""
        result=subprocess.run([sys.executable,"-c",script],input=json.dumps(dict(
            directory=self.tmp.name,key=self.key.hex(),pin=g.policy_checkpoint())),
            text=True,capture_output=True,timeout=15,check=True)
        self.assertEqual(result.stdout.strip(),"legacy_view 2")

    def test_stale_pin_and_missing_pin_cannot_start(self):
        g,_=self.gateway(self.pin)
        g.configure_route("own",expected_revision=1,mode="legacy_view")
        for pin in (self.pin,None,"0"*64):
            with self.subTest(pin_present=pin is not None),self.assertRaises(ValueError):
                self.gateway(pin)

    def test_authentic_old_file_cannot_replay_against_latest_pin(self):
        old=self.store.path.read_bytes()
        g,t=self.gateway(self.pin)
        g.configure_route("own",expected_revision=1,mode="legacy_view")
        latest=g.policy_checkpoint()
        self.store.path.write_bytes(old)
        with self.assertRaises(ValueError):
            self.gateway(latest)
        self.assertEqual(self.http(g,t),(503,{"error":"review_unavailable"}))
        self.assertEqual(self.reads,[])

    def test_provisioning_does_not_overwrite(self):
        before=self.store.path.read_bytes()
        with self.assertRaises(FileExistsError):
            initialize_review_policies(self.store,self.routes)
        self.assertEqual(self.store.path.read_bytes(),before)

    def test_wrong_key_and_scope_binding_rejected(self):
        with self.assertRaises(ValueError):
            self.gateway(self.pin,PinnedRouteStore(self.tmp.name,token_bytes(32)))
        with self.assertRaises(ValueError):
            self.gateway(self.pin,routes=(replace(self.routes[0],scope=SIBLING),self.routes[1]))

    def test_tampering_even_with_new_untrusted_digest(self):
        data=json.loads(self.store.path.read_bytes())
        data["body"]["policies"]["own"]=["legacy_view",2]
        raw=json.dumps(data,sort_keys=True,separators=(",",":")).encode()
        self.store.path.write_bytes(raw)
        with self.assertRaises(ValueError):
            self.gateway(hashlib.sha256(raw).hexdigest())

    def test_stale_writer_and_http_fail_before_provider(self):
        first,t=self.gateway(self.pin)
        second,_=self.gateway(self.pin,PinnedRouteStore(self.tmp.name,self.key))
        second.configure_route("own",expected_revision=1,mode="legacy_view")
        with self.assertRaises(ValueError):
            first.configure_route("own",expected_revision=1,mode="legacy_view")
        self.assertEqual(self.http(first,t),(503,{"error":"review_unavailable"}))
        self.assertEqual(self.reads,[])

    def test_external_change_during_provider_denies_delivery(self):
        first,t=self.gateway(self.pin)
        second,_=self.gateway(self.pin)
        self.on_read=lambda:second.configure_route("own",expected_revision=1,mode="legacy_view")
        self.assertEqual(self.http(first,t),(503,{"error":"review_unavailable"}))
        self.assertEqual(self.reads,[OWN])
        self.assertFalse(any(e.get("outcome")=="delivered" for e in self.events))

    def test_missing_file_and_symlink_fail_closed(self):
        first,t=self.gateway(self.pin)
        raw=self.store.path.read_bytes()
        self.store.path.unlink()
        self.assertEqual(self.http(first,t),(503,{"error":"review_unavailable"}))
        alternate=Path(self.tmp.name)/"copy.json"
        alternate.write_bytes(raw)
        self.store.path.symlink_to(alternate)
        self.assertEqual(self.http(first,t),(503,{"error":"review_unavailable"}))
        self.assertEqual(self.reads,[])

    def test_failure_before_write_preserves_prior_state(self):
        g,t=self.gateway(self.pin)
        with patch.object(self.store,"_write",side_effect=OSError("injected")):
            with self.assertRaises(OSError):
                g.configure_route("own",expected_revision=1,mode="legacy_view")
        self.assertEqual(g.policy_checkpoint(),self.pin)
        self.assertEqual(self.http(g,t)[1]["route_revision"],1)

    def test_failure_after_replace_requires_operator_recovery(self):
        g,t=self.gateway(self.pin)
        original=self.store._write
        def lost(raw,exclusive):
            original(raw,exclusive)
            raise OSError("simulated failure after replacement")
        with patch.object(self.store,"_write",side_effect=lost):
            with self.assertRaises(OSError):
                g.configure_route("own",expected_revision=1,mode="legacy_view")
        self.assertEqual(self.http(g,t),(503,{"error":"review_unavailable"}))
        with self.assertRaises(ValueError):
            self.gateway(self.pin)
        self.assertEqual(self.reads,[])


if __name__=="__main__":
    unittest.main()
