"""Institutional LAB: real RSA signatures, SQLite directory/feed, TCP and recovery."""
from contextlib import closing
from datetime import timedelta
from http.client import HTTPConnection
from pathlib import Path
from secrets import token_bytes
from tempfile import TemporaryDirectory
from threading import Thread
from base64 import urlsafe_b64encode
import json
import sqlite3
import unittest

import jwt
from cryptography.hazmat.primitives.asymmetric import padding,rsa
from cryptography.hazmat.primitives import hashes

from quality_lab.core_gradual_integration import IntegrationBatch
from quality_lab.core_institutional_auth import InstitutionalSessions, VerificationKey
from quality_lab.core_institutional_directory import DIRECTORY_SCHEMA,SQLiteInstitutionalDirectory
from quality_lab.core_review_gateway import (InstitutionalRiskGateway,RiskGateway,RiskRoute,Sessions,
    initialize_risk_policies,recover_risk_policies,loopback_server)
from quality_lab.core_review_recovery import RecoverableRouteStore
from quality_lab.core_scoped_feed import SCHEMA,SQLiteScopedFeed
from test_core_gradual_integration import feedback
from test_core_scoped_pipeline import NOW,OWN,SIBLING,FOREIGN,CHANNEL,PRINCIPAL,complaints,insert_rows

ISSUER="https://identity.estibaq-lab.invalid"
AUDIENCE="estibaq-lab"
CLIENT="estibaq-review"
SUB="synthetic-subject-a"
OTHER_SUB="synthetic-subject-b"
OTHER="synthetic-institutional-other"


class InstitutionalLabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key_a=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        cls.key_b=rsa.generate_private_key(public_exponent=65537,key_size=2048)

    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.dir_path=root/"directory.sqlite"
        self.feed_path=root/"source.sqlite"
        self.policy_dir=root/"policy"
        self.checkpoint_dir=root/"checkpoint"
        self.policy_dir.mkdir()
        self.checkpoint_dir.mkdir()
        begin=(NOW-timedelta(days=1)).isoformat()
        end=(NOW+timedelta(days=1)).isoformat()
        with closing(sqlite3.connect(self.dir_path)) as db,db:
            db.executescript(DIRECTORY_SCHEMA)
            db.executemany("INSERT INTO identity VALUES (?,?,1)",((SUB,PRINCIPAL),(OTHER_SUB,OTHER)))
            db.executemany("INSERT INTO membership VALUES (?,?,?,?,0)",
                           ((PRINCIPAL,OWN.tenant,'["analyst"]',end),(OTHER,FOREIGN.tenant,'["analyst"]',end)))
            db.executemany("INSERT INTO scope_grant VALUES (?,?,?,?,?,?,0)",
                           ((PRINCIPAL,OWN.tenant,OWN.service,OWN.channel,begin,end),
                            (OTHER,FOREIGN.tenant,FOREIGN.service,FOREIGN.channel,begin,end)))
        with closing(sqlite3.connect(self.feed_path)) as db,db:
            db.executescript(SCHEMA)
            for scope in (OWN,FOREIGN,SIBLING,CHANNEL):
                rows=tuple(dict(r,text="طلبي ما وصل",category="delivery_delay") for r in complaints(scope))
                insert_rows(db,scope,rows)
            db.execute("INSERT INTO complaint VALUES (?,?,?,?,?)",
                       (OWN.tenant,OWN.service,OWN.channel,0,"NOT JSON non-test"))
        self.now=NOW
        self.keys=(VerificationKey("a",self.key_a.public_key()),)
        self.directory=SQLiteInstitutionalDirectory(self.dir_path)
        self.sessions=InstitutionalSessions(issuer=ISSUER,audience=AUDIENCE,client_id=CLIENT,
                         keys=lambda:self.keys,directory=self.directory.identity)
        self.feed=SQLiteScopedFeed(self.feed_path)
        self.reads=[]
        self.audit=[]
        self.on_read=lambda:None
        self.audit_key=token_bytes(32)
        def provider(scope,roles):
            self.reads.append(scope)
            batch=self.feed(scope,roles)
            self.on_read()
            # Explicit synthetic individual legacy-output fixture, not main GPT.
            return IntegrationBatch(batch,tuple(feedback(r,"محايد",8 if i==0 else 1)
                                                for i,r in enumerate(batch.rows)))
        self.routes=tuple(RiskRoute(a,s,provider) for a,s in
                          (("own",OWN),("other",FOREIGN),("sibling",SIBLING),("channel",CHANNEL)))
        self.g=self.gateway()
        self.token=self.issue()

    def gateway(self,**kwargs):
        return InstitutionalRiskGateway(sessions=kwargs.pop("sessions",self.sessions),routes=self.routes,
            clock=lambda:self.now,authorization=self.directory.authorization,
            audit_sink=self.audit.append,audit_key=self.audit_key,**kwargs)

    def claims(self,**changes):
        stamp=int(NOW.timestamp())
        return dict(iss=ISSUER,aud=AUDIENCE,sub=SUB,client_id=CLIENT,jti="fixture-session-a",
                    iat=stamp,nbf=stamp,exp=stamp+120) | changes

    def issue(self,*,key=None,kid="a",headers=None,**changes):
        return jwt.encode(self.claims(**changes),self.key_a if key is None else key,algorithm="RS256",
                          headers={"kid":kid,"typ":"at+jwt"} | (headers or {}))

    def sql(self,query,params=()):
        with closing(sqlite3.connect(self.dir_path)) as db,db:
            db.execute(query,params)

    def http(self,g=None,token=None,body='{"route":"own"}',duplicate=False):
        with loopback_server(self.g if g is None else g) as server:
            worker=Thread(target=server.serve_forever,kwargs={"poll_interval":.01},daemon=True)
            worker.start()
            conn=HTTPConnection("127.0.0.1",server.server_port,timeout=4)
            try:
                conn.putrequest("POST","/review")
                bearer="Bearer "+(self.token if token is None else token)
                conn.putheader("Authorization",bearer)
                if duplicate:
                    conn.putheader("Authorization",bearer)
                conn.putheader("Content-Type","application/json")
                conn.putheader("Content-Length",str(len(body.encode())))
                conn.endheaders(body.encode())
                response=conn.getresponse()
                self.assertEqual(response.getheader("Cache-Control"),"no-store")
                return response.status,json.loads(response.read())
            finally:
                conn.close()
                server.shutdown()
                worker.join(4)

    def test_real_rs256_two_tenant_pilot_and_exact_scope_isolation(self):
        status,report=self.http()
        self.assertEqual((status,report["counts"]["accepted"],report["counts"]["known_legacy_warnings"]),(200,5,1))
        for alias in ("other","sibling","channel"):
            self.assertEqual(self.http(body=json.dumps({"route":alias})),(403,{"error":"access_denied"}))
        other=self.issue(sub=OTHER_SUB,jti="fixture-session-b")
        status,result=self.http(token=other,body='{"route":"other"}')
        self.assertEqual((status,result["counts"]["accepted"]),(200,5))
        self.assertEqual(self.http(token=other),(403,{"error":"access_denied"}))
        self.assertEqual(self.reads,[OWN,FOREIGN])

    def test_invalid_signature_issuer_audience_client_and_unknown_key(self):
        for token in (self.issue(key=self.key_b),self.issue(iss="https://wrong.invalid"),
                      self.issue(aud="wrong"),self.issue(aud=[AUDIENCE]),self.issue(client_id="wrong"),
                      self.issue(kid="b"),self.issue(sub="unknown-subject")):
            self.assertEqual(self.http(token=token),(403,{"error":"access_denied"}))
        self.assertEqual(self.reads,[])

    def test_expiry_not_before_future_iat_and_max_lifetime(self):
        t=int(NOW.timestamp())
        for fields in ({"exp":t},{"nbf":t+1},{"iat":t+1,"nbf":t+1},
                       {"iat":t-181,"nbf":t-181,"exp":t+120},{"iat":True},
                       {"nbf":t-1},{"exp":str(t+120)}):
            self.assertEqual(self.http(token=self.issue(**fields)),(403,{"error":"access_denied"}))
        self.assertEqual(self.reads,[])

    def test_algorithm_confusion_header_injection_and_privilege_claim_rejected(self):
        hs=jwt.encode(self.claims(),token_bytes(32),algorithm="HS256",headers={"kid":"a","typ":"at+jwt"})
        for token in (hs,self.issue(headers={"typ":"JWT"}),self.issue(headers={"jku":"https://wrong.invalid"}),
                      self.issue(headers={"crit":["x"]}),self.issue(roles=["analyst"]),self.issue(tenant=OWN.tenant)):
            self.assertEqual(self.http(token=token),(403,{"error":"access_denied"}))
        self.assertEqual(self.reads,[])

    def test_duplicate_claim_even_with_valid_signature_rejected(self):
        def part(raw):
            return urlsafe_b64encode(raw).rstrip(b"=")
        header=part(b'{"alg":"RS256","kid":"a","typ":"at+jwt"}')
        raw=json.dumps(self.claims(),separators=(",",":"))[:-1]+',"aud":"estibaq-lab"}'
        message=header+b"."+part(raw.encode())
        sig=self.key_a.sign(message,padding.PKCS1v15(),hashes.SHA256())
        token=(message+b"."+part(sig)).decode()
        self.assertEqual(self.http(token=token),(403,{"error":"access_denied"}))
        self.assertEqual(self.reads,[])

    def test_opaque_duplicate_and_oversized_bearer_profiles_rejected(self):
        for token,duplicate in ((Sessions().issue(PRINCIPAL,NOW),False),(self.token,True),
                                ("a"*4100+".b.c",False)):
            self.assertEqual(self.http(token=token,duplicate=duplicate),(403,{"error":"access_denied"}))
        with self.assertRaises(ValueError):
            self.gateway(sessions=Sessions())
        with self.assertRaises(ValueError):
            RiskGateway(sessions=self.sessions,routes=self.routes,clock=lambda:NOW,
                authorization=self.directory.authorization,audit_sink=self.audit.append,audit_key=self.audit_key)
        self.assertEqual(self.reads,[])

    def test_directory_not_token_determines_current_membership_and_grant(self):
        self.sql("UPDATE membership SET roles=? WHERE principal=?",('["viewer"]',PRINCIPAL))
        self.assertEqual(self.http(),(403,{"error":"access_denied"}))
        self.sql("UPDATE membership SET roles=? WHERE principal=?",('["analyst"]',PRINCIPAL))
        self.sql("UPDATE scope_grant SET revoked=1 WHERE principal=?",(PRINCIPAL,))
        self.assertEqual(self.http(),(403,{"error":"access_denied"}))
        self.assertEqual(self.reads,[])

    def test_subject_disable_and_jti_revocation_before_read(self):
        self.sql("UPDATE identity SET enabled=0 WHERE subject=?",(SUB,))
        self.assertEqual(self.http(),(403,{"error":"access_denied"}))
        self.sql("UPDATE identity SET enabled=1 WHERE subject=?",(SUB,))
        self.sql("INSERT INTO revoked_token VALUES (?)",("fixture-session-a",))
        self.assertEqual(self.http(),(403,{"error":"access_denied"}))
        self.assertEqual(self.reads,[])

    def test_jti_revocation_during_provider_prevents_delivery(self):
        self.on_read=lambda:self.sql("INSERT INTO revoked_token VALUES (?)",("fixture-session-a",))
        self.assertEqual(self.http(),(403,{"error":"access_denied"}))
        self.assertEqual(self.reads,[OWN])
        self.assertFalse(any(e.get("outcome")=="delivered" for e in self.audit))

    def test_scope_revocation_during_provider_prevents_delivery(self):
        self.on_read=lambda:self.sql("UPDATE scope_grant SET revoked=1 WHERE principal=?",(PRINCIPAL,))
        self.assertEqual(self.http(),(403,{"error":"access_denied"}))
        self.assertFalse(any(e.get("outcome")=="delivered" for e in self.audit))

    def test_expiry_during_provider_prevents_delivery(self):
        def expire():
            self.now=NOW+timedelta(seconds=120)
        self.on_read=expire
        self.assertEqual(self.http(),(403,{"error":"access_denied"}))

    def test_authorization_directory_unavailable_fails_closed(self):
        self.dir_path.unlink()
        self.assertEqual(self.http(),(403,{"error":"access_denied"}))
        self.assertEqual(self.reads,[])

    def test_key_rotation_and_retirement_applies_to_existing_sessions(self):
        other=self.issue(key=self.key_b,kid="b",jti="fixture-rotated")
        self.keys=(VerificationKey("a",self.key_a.public_key()),VerificationKey("b",self.key_b.public_key()))
        self.assertEqual(self.http()[0],200)
        self.assertEqual(self.http(token=other)[0],200)
        self.keys=(VerificationKey("b",self.key_b.public_key()),)
        self.assertEqual(self.http(),(403,{"error":"access_denied"}))
        self.assertEqual(self.http(token=other)[0],200)

    def test_duplicate_key_registry_and_malformed_roles_fail_closed(self):
        self.keys=(VerificationKey("a",self.key_a.public_key()),VerificationKey("a",self.key_b.public_key()))
        self.assertEqual(self.http(),(403,{"error":"access_denied"}))
        self.keys=(VerificationKey("a",self.key_a.public_key()),)
        self.sql("UPDATE membership SET roles=? WHERE principal=?",('["analyst","unknown"]',PRINCIPAL))
        self.assertEqual(self.http(),(503,{"error":"review_unavailable"}))
        self.assertEqual(self.reads,[])

    def test_key_retired_during_provider_prevents_delivery(self):
        def retire():
            self.keys=(VerificationKey("b",self.key_b.public_key()),)
        self.on_read=retire
        self.assertEqual(self.http(),(403,{"error":"access_denied"}))

    def test_signed_token_switch_matrix_and_privacy(self):
        status,before=self.http()
        self.assertEqual(status,200)
        self.g.configure_route("own",expected_revision=1,mode="parallel_risk")
        status,shadow=self.http()
        self.assertEqual(status,200)
        self.assertTrue(shadow["shadow_rehearsal_complete"])
        self.g.configure_route("own",expected_revision=2,mode="candidate_text")
        status,new=self.http()
        self.assertEqual(status,200)
        self.assertIsNone(new["legacy_structured"])
        self.g.configure_route("own",expected_revision=3,mode="legacy_structured")
        status,rollback=self.http()
        self.assertEqual(status,200)
        self.assertEqual(before["legacy_structured"],rollback["legacy_structured"])
        self.assertEqual([r["route_revision"] for r in (before,shadow,new,rollback)],[1,2,3,4])
        for r in (before,shadow,new,rollback):
            self.assertEqual(r["counts"]["known_legacy_warnings"],1)
            self.assertFalse(r["production_switch_authorized"])
        output=json.dumps([before,shadow,new,rollback,self.audit],ensure_ascii=False)
        for secret in (SUB,PRINCIPAL,OWN.tenant,self.token,"fixture-session-a","طلبي ما وصل","shared-0"):
            self.assertNotIn(secret,output)

    def test_policy_restore_reuses_current_directory_and_never_resurrects_grant(self):
        k,ck=token_bytes(32),token_bytes(32)
        store=RecoverableRouteStore(self.policy_dir,k,self.checkpoint_dir,ck)
        g=self.gateway(policy_store=store,policy_pin=initialize_risk_policies(store,self.routes))
        g.configure_route("own",expected_revision=1,mode="parallel_risk")
        self.assertTrue(self.http(g)[1]["shadow_rehearsal_complete"])
        g.configure_route("own",expected_revision=2,mode="candidate_text")
        store.path.unlink()
        self.sql("UPDATE scope_grant SET revoked=1 WHERE principal=?",(PRINCIPAL,))
        new_store=RecoverableRouteStore(self.policy_dir,k,self.checkpoint_dir,ck)
        pin=recover_risk_policies(new_store,self.routes,restore_missing=True)
        restored=self.gateway(policy_store=new_store,policy_pin=pin)
        self.assertEqual(self.http(restored),(403,{"error":"access_denied"}))
        self.assertEqual(self.http(restored,token=self.issue(sub=OTHER_SUB,jti="fixture-session-b"),
                                   body='{"route":"other"}')[0],200)
        self.sql("UPDATE scope_grant SET revoked=0 WHERE principal=?",(PRINCIPAL,))
        self.assertEqual(self.http(restored)[1]["runtime_mode"],"candidate_text")
        restored.configure_route("own",expected_revision=3,mode="legacy_structured")
        self.assertEqual(self.http(restored)[1]["route_revision"],4)


if __name__=="__main__":
    unittest.main()
