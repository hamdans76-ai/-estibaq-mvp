"""Actual local adapter invocation and rollback over ephemeral loopback HTTP."""
from dataclasses import replace
from datetime import timedelta
from http.client import HTTPConnection
import json
from pathlib import Path
from secrets import token_bytes
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from quality_lab import core_risk_runtime as runtime
from quality_lab.core_gradual_integration import IntegrationBatch
from quality_lab.core_membership import Membership
from quality_lab.core_review_gateway import (ReviewGateway, ReviewRoute, RiskGateway, RiskRoute,
    Sessions, initialize_review_policies, initialize_risk_policies, recover_risk_policies, loopback_server)
from quality_lab.core_review_recovery import RecoverableRouteStore
from quality_lab.core_scoped_pipeline import ScopedBatch, ScopeGrant
from test_core_gradual_integration import fixture_cases, feedback
from test_core_scoped_pipeline import NOW, OWN, SIBLING, PRINCIPAL, ROLE


class RiskRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.sessions=Sessions()
        self.token=self.sessions.issue(PRINCIPAL,NOW)
        self.members=(Membership(PRINCIPAL,OWN.tenant,ROLE,NOW+timedelta(days=1)),)
        self.grants=(ScopeGrant(PRINCIPAL,OWN,NOW-timedelta(days=1),NOW+timedelta(days=1)),)
        self.batch=dict(fixture_cases())["group_without_individual_warning"]
        self.reads=[]
        self.audit=[]
        self.on_read=lambda:None
        self.now=NOW
        def provider(scope,roles):
            self.reads.append(scope)
            self.on_read()
            return self.batch
        self.routes=(RiskRoute("own",OWN,provider),RiskRoute("sibling",SIBLING,provider))
        self.key=token_bytes(32)
        self.g=self.gateway()

    def gateway(self,**kwargs):
        return RiskGateway(sessions=self.sessions,routes=kwargs.pop('routes',self.routes),clock=lambda:self.now,
            authorization=lambda:(self.members,self.grants),audit_sink=self.audit.append,
            audit_key=self.key,**kwargs)

    def http(self,g=None,body='{"route":"own"}'):
        with loopback_server(self.g if g is None else g) as server:
            worker=Thread(target=server.serve_forever,kwargs={"poll_interval":.01},daemon=True)
            worker.start()
            conn=HTTPConnection("127.0.0.1",server.server_port,timeout=4)
            try:
                conn.request("POST","/review",body=body,
                             headers={"Authorization":"Bearer "+self.token,"Content-Type":"application/json"})
                reply=conn.getresponse()
                data=json.loads(reply.read())
                self.assertEqual(reply.getheader("Cache-Control"),"no-store")
                return reply.status,data
            finally:
                conn.close()
                server.shutdown()
                worker.join(4)

    def switch(self,mode,revision,g=None):
        return (self.g if g is None else g).configure_route("own",expected_revision=revision,mode=mode)

    def shadow(self,g=None):
        self.switch("parallel_risk",1,g)
        self.assertEqual(self.http(g)[0],200)

    def promote(self,g=None):
        self.shadow(g)
        self.switch("candidate_text",2,g)

    def test_actual_invocations_and_results_before_parallel_candidate_rollback(self):
        with patch.object(runtime,"structured_risk",wraps=runtime.structured_risk) as old, \
             patch.object(runtime,"text_risk",wraps=runtime.text_risk) as new:
            status,before=self.http()
            self.assertEqual((status,old.call_count,new.call_count),(200,1,0))
            self.assertEqual(before["legacy_structured"]["candidates"],[])
            self.assertIsNone(before["candidate_text"])
            self.switch("parallel_risk",1)
            status,parallel=self.http()
            self.assertEqual((status,old.call_count,new.call_count),(200,2,1))
            self.assertEqual(len(parallel["candidate_text"]["candidates"]),1)
            self.assertTrue(parallel["shadow_rehearsal_complete"])
            self.switch("candidate_text",2)
            status,candidate=self.http()
            self.assertEqual((status,old.call_count,new.call_count),(200,2,2))
            self.assertIsNone(candidate["legacy_structured"])
            self.assertEqual(candidate["candidate_text"],parallel["candidate_text"])
            self.switch("legacy_structured",3)
            status,rollback=self.http()
            self.assertEqual((status,old.call_count,new.call_count),(200,3,2))
            self.assertEqual(rollback["legacy_structured"],before["legacy_structured"])
            self.assertEqual([before["route_revision"],parallel["route_revision"],
                              candidate["route_revision"],rollback["route_revision"]],[1,2,3,4])
            self.assertEqual(self.reads,[OWN]*4)

    def test_candidate_failure_no_silent_fallback_then_explicit_rollback(self):
        self.promote()
        with patch.object(runtime,"text_risk",side_effect=RuntimeError("private failure")), \
             patch.object(runtime,"structured_risk",wraps=runtime.structured_risk) as old:
            self.assertEqual(self.http(),(503,{"error":"review_unavailable"}))
            self.assertEqual(old.call_count,0)
            self.switch("legacy_structured",3)
            status,report=self.http()
            self.assertEqual((status,old.call_count,report["route_revision"]),(200,1,4))
            self.assertIsNone(report["candidate_text"])

    def test_shadow_failure_keeps_known_warning_and_blocks_switch(self):
        self.batch=dict(fixture_cases())["single_legacy_high"]
        self.switch("parallel_risk",1)
        with patch.object(runtime,"text_risk",side_effect=RuntimeError("private failure")):
            status,report=self.http()
        self.assertEqual(status,200)
        self.assertEqual(report["status"],"degraded_shadow")
        self.assertEqual(report["candidate_text"]["status"],"unavailable")
        self.assertIsNone(report["candidate_text"]["candidates"])
        self.assertTrue(report["cases"][0]["legacy_warning"])
        with self.assertRaises(ValueError):
            self.switch("candidate_text",2)

    def test_degraded_shadow_invalidates_previous_ready_result(self):
        self.shadow()
        with patch.object(runtime,"text_risk",side_effect=RuntimeError("failure")):
            self.assertEqual(self.http()[1]["status"],"degraded_shadow")
        with self.assertRaises(ValueError):
            self.switch("candidate_text",2)

    def test_direct_promotion_and_promotion_without_shadow_rejected(self):
        with self.assertRaises(ValueError):
            self.switch("candidate_text",1)
        self.switch("parallel_risk",1)
        with self.assertRaises(ValueError):
            self.switch("candidate_text",2)

    def test_incomplete_or_empty_legacy_snapshot_does_not_qualify_shadow(self):
        self.switch("parallel_risk",1)
        for batch in (dict(fixture_cases())["missing_legacy"],IntegrationBatch(ScopedBatch(OWN,(),()),())):
            self.batch=batch
            self.assertFalse(self.http()[1]["shadow_rehearsal_complete"])
            with self.assertRaises(ValueError):
                self.switch("candidate_text",2)

    def test_candidate_only_preserves_individual_warning_and_unknown(self):
        self.batch=dict(fixture_cases())["single_legacy_high"]
        self.promote()
        report=self.http()[1]
        self.assertTrue(report["cases"][0]["legacy_warning"])
        self.assertTrue(report["cases"][0]["review_required"])
        self.batch=dict(fixture_cases())["missing_legacy"]
        report=self.http()[1]
        self.assertIsNone(report["cases"][0]["legacy_warning"])
        self.assertTrue(report["cases"][0]["review_required"])

    def test_scope_denial_prevents_engine_and_provider_invocation(self):
        with patch.object(runtime,"structured_risk",wraps=runtime.structured_risk) as old, \
             patch.object(runtime,"text_risk",wraps=runtime.text_risk) as new:
            self.assertEqual(self.http(body='{"route":"sibling"}'),(403,{"error":"access_denied"}))
            self.assertEqual(self.reads,[])
            self.assertEqual((old.call_count,new.call_count),(0,0))

    def test_foreign_provider_mixed_row_rejected_before_both_engines(self):
        self.switch("parallel_risk",1)
        row=self.batch.scoped.rows[0]
        foreign=dict(row,scope=SIBLING)
        self.batch=replace(self.batch,scoped=replace(self.batch.scoped,rows=self.batch.scoped.rows+(foreign,)))
        with patch.object(runtime,"structured_risk",wraps=runtime.structured_risk) as old, \
             patch.object(runtime,"text_risk",wraps=runtime.text_risk) as new:
            self.assertEqual(self.http(),(503,{"error":"review_unavailable"}))
            self.assertEqual((old.call_count,new.call_count),(0,0))

    def test_invalid_timestamp_cannot_be_bypassed_by_rollback(self):
        row=dict(self.batch.scoped.rows[0],published_at="invalid")
        self.batch=IntegrationBatch(ScopedBatch(OWN,(row,),()),(feedback(row),))
        self.assertEqual(self.http(),(503,{"error":"review_unavailable"}))
        self.switch("parallel_risk",1)
        self.assertEqual(self.http(),(503,{"error":"review_unavailable"}))

    def test_legacy_failure_in_shadow_does_not_silently_use_candidate(self):
        self.switch("parallel_risk",1)
        with patch.object(runtime,"structured_risk",side_effect=RuntimeError("failure")), \
             patch.object(runtime,"text_risk",wraps=runtime.text_risk) as new:
            self.assertEqual(self.http(),(503,{"error":"review_unavailable"}))
            self.assertEqual(new.call_count,0)

    def test_http_client_cannot_choose_mode_or_trigger_transition(self):
        self.assertEqual(self.http(body='{"route":"own","mode":"candidate_text"}'),
                         (400,{"error":"request_rejected"}))
        self.assertEqual(self.reads,[])
        self.assertEqual(self.http()[1]["runtime_mode"],"legacy_structured")

    def test_inflight_configuration_change_and_revoked_session_reject_delivery(self):
        self.on_read=lambda:self.switch("parallel_risk",1)
        self.assertEqual(self.http(),(403,{"error":"access_denied"}))
        self.on_read=lambda:self.sessions.revoke(self.token)
        self.assertEqual(self.http(),(403,{"error":"access_denied"}))
        self.assertFalse(any(e.get("outcome")=="delivered" for e in self.audit))

    def test_no_raw_data_or_production_flags_in_any_mode(self):
        self.batch=dict(fixture_cases())["single_legacy_high"]
        reports=[self.http()[1]]
        self.switch("parallel_risk",1)
        reports.append(self.http()[1])
        self.switch("candidate_text",2)
        reports.append(self.http()[1])
        for r in reports:
            self.assertTrue(r["synthetic"])
            for k in ("production_switch_authorized","accuracy_established","auto_alert","auto_escalation"):
                self.assertIs(r[k],False)
        output=json.dumps([reports,self.audit],ensure_ascii=False)
        for private in (self.token,PRINCIPAL,OWN.tenant,self.batch.scoped.rows[0]["source_id"],
                        self.batch.scoped.rows[0]["text"],"synthetic-cause","synthetic-action"):
            self.assertNotIn(private,output)

    def test_durable_switch_restart_and_explicit_rollback(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            policy=root/"policy"
            checkpoints=root/"checkpoints"
            policy.mkdir()
            checkpoints.mkdir()
            k,ck=token_bytes(32),token_bytes(32)
            store=RecoverableRouteStore(policy,k,checkpoints,ck)
            pin=initialize_risk_policies(store,self.routes)
            g=self.gateway(policy_store=store,policy_pin=pin)
            self.promote(g)
            fresh=RecoverableRouteStore(policy,k,checkpoints,ck)
            current=recover_risk_policies(fresh,self.routes)
            self.assertNotEqual(current,pin)
            restarted=self.gateway(policy_store=fresh,policy_pin=current)
            self.assertEqual(self.http(restarted)[1]["runtime_mode"],"candidate_text")
            self.switch("legacy_structured",3,restarted)
            self.assertEqual(self.http(restarted)[1]["route_revision"],4)
            legacy_routes=tuple(ReviewRoute(r.alias,r.scope,r.provider) for r in self.routes)
            with self.assertRaises(ValueError):
                ReviewGateway(sessions=self.sessions,routes=legacy_routes,clock=lambda:self.now,
                    authorization=lambda:(self.members,self.grants),audit_sink=self.audit.append,
                    audit_key=self.key,policy_store=fresh,policy_pin=restarted.policy_checkpoint())

    def test_shadow_eligibility_must_be_reestablished_after_restart(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            policy=root/"p"
            checkpoint=root/"c"
            policy.mkdir()
            checkpoint.mkdir()
            k,ck=token_bytes(32),token_bytes(32)
            store=RecoverableRouteStore(policy,k,checkpoint,ck)
            g=self.gateway(policy_store=store,policy_pin=initialize_risk_policies(store,self.routes))
            self.shadow(g)
            fresh=RecoverableRouteStore(policy,k,checkpoint,ck)
            restarted=self.gateway(policy_store=fresh,policy_pin=recover_risk_policies(fresh,self.routes))
            with self.assertRaises(ValueError):
                self.switch("candidate_text",2,restarted)
            self.assertTrue(self.http(restarted)[1]["shadow_rehearsal_complete"])
            self.switch("candidate_text",2,restarted)

    def test_failed_synchronous_delivery_does_not_qualify_shadow(self):
        self.switch("parallel_risk",1)
        def failed_emit(report):
            raise OSError("injected write failure")
        with self.assertRaises(OSError):
            self.g.review(self.token,"own",emit=failed_emit)
        with self.assertRaises(ValueError):
            self.switch("candidate_text",2)
        self.assertEqual(self.http()[0],200)
        self.switch("candidate_text",2)

    def test_view_gateway_cannot_use_actual_risk_modes(self):
        legacy_routes=tuple(ReviewRoute(r.alias,r.scope,r.provider) for r in self.routes)
        g=ReviewGateway(sessions=self.sessions,routes=legacy_routes,clock=lambda:self.now,
            authorization=lambda:(self.members,self.grants),audit_sink=self.audit.append,audit_key=self.key)
        with self.assertRaises(ValueError):
            g.configure_route("own",expected_revision=1,mode="candidate_text")
        with self.assertRaises(ValueError):
            self.gateway(routes=(replace(self.routes[0],initial_mode="candidate_text"),))


if __name__=="__main__":
    unittest.main()
