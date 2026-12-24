"""Actual loopback HTTP integration tests, synthetic fixtures only."""
from dataclasses import replace
from datetime import timedelta
from http.client import HTTPConnection
from secrets import token_bytes, token_urlsafe
from threading import Event, Thread
import json
import unittest

from quality_lab.core_gradual_integration import IntegrationBatch
from quality_lab.core_membership import Membership
from quality_lab.core_review_gateway import ReviewGateway, ReviewRoute, Sessions, loopback_server
from quality_lab.core_scoped_pipeline import ScopedBatch, ScopeGrant
from test_core_gradual_integration import fixture_cases, feedback
from test_core_scoped_pipeline import NOW, OWN, SIBLING, FOREIGN, CHANNEL, PRINCIPAL, ROLE, complaints


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.sessions=Sessions()
        self.now=NOW
        self.token=self.sessions.issue(PRINCIPAL,self.now)
        self.members=(Membership(PRINCIPAL,OWN.tenant,ROLE,NOW+timedelta(days=1)),)
        self.grants=(ScopeGrant(PRINCIPAL,OWN,NOW-timedelta(days=1),NOW+timedelta(days=1)),)
        self.batch=dict(fixture_cases())["single_legacy_high"]
        self.reads=[]
        self.audit=[]
        self.on_read=lambda: None
        self.on_audit=lambda event: None
        def provider(scope,roles):
            self.reads.append(scope)
            self.on_read()
            return self.batch
        def audit(event):
            self.on_audit(event)
            self.audit.append(event)
        self.gateway=ReviewGateway(sessions=self.sessions,
            routes=tuple(ReviewRoute(a,s,provider) for a,s in
                         (("own",OWN),("sibling",SIBLING),("foreign",FOREIGN),("channel",CHANNEL))),
            clock=lambda:self.now,authorization=lambda:(self.members,self.grants),
            audit_sink=audit,audit_key=token_bytes(32))
        self.server=loopback_server(self.gateway)
        self.thread=Thread(target=self.server.serve_forever,kwargs={"poll_interval":.01},daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join,2)
        self.addCleanup(self.server.shutdown)

    def request(self,body=None,*,token=None,path="/review",method="POST",auth=True,duplicate_auth=False,
                content_type="application/json"):
        if body is None:
            body='{"route":"own"}'
        token=self.token if token is None else token
        connection=HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
        try:
            connection.putrequest(method,path)
            if auth:
                connection.putheader("Authorization","Bearer "+token)
                if duplicate_auth:
                    connection.putheader("Authorization","Bearer "+token)
            connection.putheader("Content-Type",content_type)
            payload=body.encode()
            connection.putheader("Content-Length",str(len(payload)))
            connection.endheaders(payload)
            response=connection.getresponse()
            self.assertEqual(response.getheader("Cache-Control"),"no-store")
            return response.status,json.loads(response.read())
        finally:
            connection.close()

    def test_actual_http_parallel_warning_and_privacy(self):
        self.assertEqual(self.server.server_address[0],"127.0.0.1")
        status,result=self.request()
        self.assertEqual(status,200)
        self.assertEqual(self.reads,[OWN])
        self.assertEqual(result["counts"]["known_legacy_warnings"],1)
        self.assertTrue(result["cases"][0]["review_required"])
        self.assertFalse(result["auto_alert"])
        self.assertFalse(result["production_switch_authorized"])
        data=json.dumps([result,self.audit],ensure_ascii=False)
        for secret in (self.token,PRINCIPAL,OWN.tenant,self.batch.scoped.rows[0]["text"],
                       "synthetic-cause","synthetic-action",self.batch.scoped.rows[0]["source_id"]):
            self.assertNotIn(secret,data)
        self.assertEqual(self.audit[-1]["outcome"],"delivered")

    def test_bad_missing_duplicate_bearer_and_ungranted_routes(self):
        cases=[self.request(token=token_urlsafe(32)),self.request(auth=False),
               self.request(duplicate_auth=True),self.request('{"route":"unknown"}'),
               self.request('{"route":"foreign"}'),self.request('{"route":"sibling"}'),
               self.request('{"route":"channel"}')]
        self.assertEqual(cases,[(403,{"error":"access_denied"})]*7)
        self.assertEqual(self.reads,[])

    def test_no_untrusted_roles_or_scope_parameters_and_duplicate_json(self):
        for body in ('{"route":"own","principal":"staff"}','{"route":"own","roles":["analyst"]}',
                     '{"route":"own","route":"foreign"}','{"route":"own","token":"bad"}',
                     '{"route":123}','not-json'):
            self.assertEqual(self.request(body),(400,{"error":"request_rejected"}))
        self.assertEqual(self.request(content_type="text/plain")[0],400)
        self.assertEqual(self.request(path="/review?token=bad")[0],404)
        self.assertEqual(self.request(method="GET")[0],405)
        self.assertEqual(self.reads,[])

    def test_session_revocation_and_expiry_before_read(self):
        self.sessions.revoke(self.token)
        self.assertEqual(self.request()[0],403)
        self.token=self.sessions.issue(PRINCIPAL,NOW,ttl=timedelta(seconds=1))
        self.now=NOW+timedelta(seconds=1)
        self.assertEqual(self.request()[0],403)
        self.assertEqual(self.reads,[])

    def test_session_revoked_while_provider_runs_not_delivered(self):
        self.on_read=lambda:self.sessions.revoke(self.token)
        self.assertEqual(self.request(),(403,{"error":"access_denied"}))
        self.assertEqual(self.reads,[OWN])
        self.assertEqual(self.audit[-1]["outcome"],"denied")

    def test_session_expires_while_provider_runs_not_delivered(self):
        self.token=self.sessions.issue(PRINCIPAL,NOW,ttl=timedelta(seconds=1))
        def expire():
            self.now=NOW+timedelta(seconds=1)
        self.on_read=expire
        self.assertEqual(self.request()[0],403)
        self.assertEqual(self.audit[-1]["outcome"],"denied")

    def test_grant_revoked_during_read_not_delivered(self):
        def revoke():
            self.grants=(replace(self.grants[0],revoked=True),)
        self.on_read=revoke
        self.assertEqual(self.request()[0],403)
        self.assertEqual(self.reads,[OWN])
        self.assertEqual(self.audit[-1]["outcome"],"denied")
        self.assertEqual(self.request()[0],403)
        self.assertEqual(self.reads,[OWN])

    def test_roles_change_during_read_not_delivered(self):
        def changed():
            self.members=(replace(self.members[0],roles=frozenset({"analyst","viewer"})),)
        self.on_read=changed
        self.assertEqual(self.request()[0],403)
        self.assertEqual(self.audit[-1]["outcome"],"denied")

    def test_other_principal_and_scope_never_cross(self):
        other="synthetic-other"
        self.members+=(Membership(other,FOREIGN.tenant,ROLE,NOW+timedelta(days=1)),)
        self.grants+=(ScopeGrant(other,FOREIGN,NOW-timedelta(days=1),NOW+timedelta(days=1)),)
        self.token=self.sessions.issue(other,NOW)
        self.assertEqual(self.request()[0],403)
        self.assertEqual(self.reads,[])
        row=complaints(FOREIGN)[0]
        self.batch=IntegrationBatch(ScopedBatch(FOREIGN,(row,),()),(feedback(row,score=1),))
        status,result=self.request('{"route":"foreign"}')
        self.assertEqual(status,200)
        self.assertEqual(result["counts"]["known_legacy_warnings"],0)
        self.assertEqual(self.reads,[FOREIGN])

    def test_failure_and_audit_failure_do_not_return_result(self):
        def bad():
            raise RuntimeError("private-provider-error")
        self.on_read=bad
        self.assertEqual(self.request(),(503,{"error":"review_unavailable"}))
        self.on_read=lambda:None
        def failure(event):
            if event["action"]=="loopback_review_delivery":
                raise RuntimeError("private-audit-error")
        self.on_audit=failure
        self.assertEqual(self.request(),(503,{"error":"review_unavailable"}))

    def test_missing_legacy_result_not_false_warning(self):
        self.batch=dict(fixture_cases())["missing_legacy"]
        status,result=self.request()
        self.assertEqual(status,200)
        self.assertIsNone(result["cases"][0]["legacy_warning"])
        self.assertFalse(result["legacy_complete"])
        self.assertTrue(result["cases"][0]["review_required"])

    def test_bad_session_ttl_and_storage_no_raw_bearer(self):
        with self.assertRaises(ValueError):
            self.sessions.issue(PRINCIPAL,NOW,ttl=timedelta(minutes=6))
        with self.assertRaises(PermissionError):
            self.sessions.authenticate(self.token,NOW-timedelta(seconds=1))
        second=self.sessions.issue(PRINCIPAL,NOW)
        self.assertNotEqual(self.token,second)
        self.assertNotIn(self.token,repr(self.sessions._entries))
        self.assertNotIn(second,repr(self.sessions._entries))


    def test_actual_http_before_parallel_rollback_view(self):
        first=self.gateway.configure_route("own",expected_revision=1,mode="legacy_view")
        self.assertEqual(first.revision,2)
        status,before=self.request()
        self.assertEqual(status,200)
        self.assertEqual(before["review_mode"],"legacy_view")
        self.assertNotIn("group_review",before)
        self.assertEqual(before["counts"]["known_legacy_warnings"],1)
        self.assertTrue(before["cases"][0]["legacy_review_required"])
        enabled=self.gateway.configure_route("own",expected_revision=2,mode="parallel")
        status,parallel=self.request()
        self.assertEqual(status,200)
        self.assertEqual(enabled.revision,parallel["route_revision"])
        self.assertIn("group_review",parallel)
        self.assertTrue(parallel["cases"][0]["legacy_warning"])
        rolled=self.gateway.configure_route("own",expected_revision=3,mode="legacy_view")
        status,after=self.request()
        self.assertEqual(status,200)
        self.assertEqual(rolled.revision,4)
        self.assertEqual(after["route_revision"],4)
        self.assertEqual({k:v for k,v in before.items() if k!="route_revision"},
                         {k:v for k,v in after.items() if k!="route_revision"})
        self.assertEqual(self.reads,[OWN]*3)
        self.assertFalse(after["auto_alert"])
        self.assertFalse(after["production_switch_authorized"])
        changes=[x for x in self.audit if x["action"]=="loopback_route_change"]
        self.assertEqual([x["revision"] for x in changes],[2,3,4])
        self.assertNotIn(OWN.tenant,json.dumps(changes))

    def test_stale_or_unsupported_operator_mode_rejected(self):
        self.gateway.configure_route("own",expected_revision=1,mode="legacy_view")
        for kwargs in (dict(expected_revision=1,mode="parallel"),dict(expected_revision=True,mode="parallel"),
                       dict(expected_revision=2,mode="candidate_only"),dict(expected_revision=2,mode="legacy_view")):
            with self.assertRaises(ValueError):
                self.gateway.configure_route("own",**kwargs)
        status,out=self.request()
        self.assertEqual(status,200)
        self.assertEqual((out["review_mode"],out["route_revision"]),("legacy_view",2))

    def test_configuration_audit_failure_does_not_change_policy(self):
        def failed(event):
            if event["action"]=="loopback_route_change":
                raise RuntimeError("private-audit-error")
        self.on_audit=failed
        with self.assertRaises(RuntimeError):
            self.gateway.configure_route("own",expected_revision=1,mode="legacy_view")
        self.on_audit=lambda event:None
        status,result=self.request()
        self.assertEqual(status,200)
        self.assertEqual((result["review_mode"],result["route_revision"]),("parallel",1))

    def test_inflight_policy_change_blocks_previous_result(self):
        self.on_read=lambda:self.gateway.configure_route("own",expected_revision=1,mode="legacy_view")
        self.assertEqual(self.request(),(403,{"error":"access_denied"}))
        self.assertEqual(self.audit[-1]["outcome"],"denied")
        self.on_read=lambda:None
        status,result=self.request()
        self.assertEqual(status,200)
        self.assertEqual((result["review_mode"],result["route_revision"]),("legacy_view",2))

    def test_inflight_same_mode_aba_change_still_blocks_result(self):
        def roundtrip():
            self.gateway.configure_route("own",expected_revision=1,mode="legacy_view")
            self.gateway.configure_route("own",expected_revision=2,mode="parallel")
        self.on_read=roundtrip
        self.assertEqual(self.request(),(403,{"error":"access_denied"}))
        self.on_read=lambda:None
        status,result=self.request()
        self.assertEqual(status,200)
        self.assertEqual((result["review_mode"],result["route_revision"]),("parallel",3))

    def test_unrelated_scope_config_does_not_invalidate_own_view(self):
        self.on_read=lambda:self.gateway.configure_route("sibling",expected_revision=1,mode="legacy_view")
        status,result=self.request()
        self.assertEqual(status,200)
        self.assertEqual((result["review_mode"],result["route_revision"]),("parallel",1))
        self.on_read=lambda:None
        self.assertEqual(self.request('{"route":"sibling"}')[0],403)
        self.assertEqual(self.reads,[OWN])

    def test_request_cannot_request_mode_or_configuration(self):
        self.assertEqual(self.request('{"route":"own","mode":"legacy_view"}')[0],400)
        self.assertEqual(self.request('{"route":"own","revision":1}')[0],400)
        self.assertEqual(self.request(path="/configure")[0],404)
        self.assertEqual(self.reads,[])

    def test_legacy_view_preserves_explicit_missing_warning(self):
        self.batch=dict(fixture_cases())["missing_legacy"]
        self.gateway.configure_route("own",expected_revision=1,mode="legacy_view")
        status,result=self.request()
        self.assertEqual(status,200)
        self.assertEqual(result["status"],"legacy_incomplete")
        self.assertIsNone(result["cases"][0]["legacy_warning"])
        self.assertTrue(result["cases"][0]["legacy_review_required"])
        self.assertFalse(result["legacy_complete"])

    def test_operator_change_serializes_with_synchronous_delivery(self):
        # The HTTP handler uses this identical synchronous emission path.
        # This deterministic fixture delays the trusted write callback using
        # events; it is not an end-client receipt or network latency test.
        entered,release,config_started,config_done=Event(),Event(),Event(),Event()
        delivered=[];errors=[]
        def emit(result):
            entered.set()
            if not release.wait(2):
                raise RuntimeError("fixture timed out")
            delivered.append(result["route_revision"])
        def request_thread():
            try:
                self.gateway.review(self.token,"own",emit=emit)
            except Exception as e:
                errors.append(e)
        def configure_thread():
            config_started.set()
            try:
                self.gateway.configure_route("own",expected_revision=1,mode="legacy_view")
            except Exception as e:
                errors.append(e)
            finally:
                config_done.set()
        reader=Thread(target=request_thread,daemon=True)
        writer=Thread(target=configure_thread,daemon=True)
        reader.start()
        try:
            self.assertTrue(entered.wait(2))
            writer.start()
            self.assertTrue(config_started.wait(2))
            self.assertFalse(config_done.wait(.05))
        finally:
            release.set()
            reader.join(2)
            if writer.ident is not None:
                writer.join(2)
        self.assertEqual(errors,[])
        self.assertEqual(delivered,[1])
        self.assertTrue(config_done.is_set())
        status,result=self.request()
        self.assertEqual(status,200)
        self.assertEqual((result["review_mode"],result["route_revision"]),("legacy_view",2))


if __name__=="__main__":
    unittest.main()
