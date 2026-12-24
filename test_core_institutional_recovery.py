"""Offline recovery and actual mTLS on the synthetic institutional lab."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http.client import HTTPSConnection
from ipaddress import ip_address
import json
import hashlib
import os
from pathlib import Path
from secrets import token_bytes
import socket
from cryptography.exceptions import InvalidTag
import sqlite3
import ssl
from threading import Thread
from time import perf_counter
import unittest

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from quality_lab.core_institutional_auth import VerificationKey
from quality_lab.core_institutional_recovery import (
    Checkpoint, checkpoint_current_authority, rebuild_directory, restore_feed, snapshot_feed)
from quality_lab.core_review_gateway import (
    initialize_risk_policies, recover_risk_policies, institutional_tls_server)
from quality_lab.core_review_recovery import RecoverableRouteStore
from quality_lab.core_scoped_feed import SQLiteScopedFeed
import test_core_institutional_lab as lab
from test_core_scoped_pipeline import (
    NOW, OWN, FOREIGN, SIBLING, CHANNEL, PRINCIPAL, complaints, insert_rows, insert_doc)

DEPLOYMENT="synthetic-disaster-lab"
SCOPES=(OWN,FOREIGN,SIBLING,CHANNEL)
ROLE=frozenset({"analyst"})


class InstitutionalRecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        lab.InstitutionalLabTests.setUpClass()

    def setUp(self):
        f=lab.InstitutionalLabTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.f=f
        self.root=Path(f.tmp.name)
        self.vault=self.root/"separate-vault"
        self.vault.mkdir()
        self.feed_key=token_bytes(32)
        self.authority_key=token_bytes(32)
        self.feed_archive=self.vault/"feed.enc"
        self.authority_archive=self.vault/"authority-current.enc"
        self.feed_args=dict(deployment=DEPLOYMENT,scopes=SCOPES,key=self.feed_key,now=NOW)
        self.auth_args=dict(deployment=DEPLOYMENT,scopes=SCOPES,key=self.authority_key)

    def backup(self):
        return snapshot_feed(self.f.feed_path,self.feed_archive,generation=1,**self.feed_args)

    def authority(self,generation=1,path=None):
        return checkpoint_current_authority(self.f.dir_path,path or self.authority_archive,
                                            generation=generation,**self.auth_args)

    def test_source_recovery_excludes_real_rows_and_unlisted_scopes_and_retains_roles(self):
        f=self.f
        with closing(sqlite3.connect(f.feed_path)) as db,db:
            insert_doc(db,OWN,"shared","allowed")
            insert_doc(db,OWN,"restricted","reviewer-only",analyst=0,reviewer=1)
            insert_doc(db,OWN,"not-test","excluded",synthetic=0)
            db.execute("INSERT INTO complaint VALUES (?,?,?,?,?)",
                       ("pilot-demo-unlisted","x","y",1,"NOT JSON"))
        before=SQLiteScopedFeed(f.feed_path)(OWN,ROLE)
        cp=self.backup()
        raw=self.feed_archive.read_bytes()
        self.assertNotIn(b"reviewer-only",raw)
        self.assertNotIn("طلبي ما وصل".encode(),raw)
        self.assertEqual(self.feed_archive.stat().st_mode & 0o777,0o600)
        f.feed_path.unlink()
        restore_feed(self.feed_archive,f.feed_path,checkpoint=cp,**self.feed_args)
        self.assertEqual(SQLiteScopedFeed(f.feed_path)(OWN,ROLE),before)
        with closing(sqlite3.connect(f.feed_path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM complaint").fetchone(),(20,))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM knowledge").fetchone(),(2,))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM complaint WHERE synthetic=0").fetchone(),(0,))
        self.assertEqual(f.http()[0],200)
        self.assertEqual(f.http(body='{"route":"other"}')[0],403)

    def test_feed_only_loss_fails_closed_then_recovers_without_changing_authorization(self):
        f=self.f
        cp=self.backup()
        before=f.http()[1]["legacy_structured"]
        f.feed_path.unlink()
        self.assertEqual(f.http(),(503,{"error":"review_unavailable"}))
        f.sql("UPDATE scope_grant SET revoked=1 WHERE principal=?",(lab.OTHER,))
        restore_feed(self.feed_archive,f.feed_path,checkpoint=cp,**self.feed_args)
        self.assertEqual(f.http()[1]["legacy_structured"],before)
        other=f.issue(sub=lab.OTHER_SUB,jti="revoked-during-backup")
        self.assertEqual(f.http(token=other,body='{"route":"other"}')[0],403)

    def test_old_authority_cannot_rebuild_and_current_revocations_remain(self):
        f=self.f
        old_path=self.vault/"old.enc"
        old=self.authority(1,old_path)
        f.sql("UPDATE scope_grant SET revoked=1 WHERE principal=?",(PRINCIPAL,))
        f.sql("INSERT INTO revoked_token VALUES (?)",("fixture-session-a",))
        current=self.authority(2)
        self.assertNotEqual(old.pin,current.pin)
        f.dir_path.unlink()
        self.assertEqual(f.http()[0],403)
        with self.assertRaises(ValueError):
            rebuild_directory(old_path,f.dir_path,current_checkpoint=current,**self.auth_args)
        self.assertFalse(f.dir_path.exists())
        rebuild_directory(self.authority_archive,f.dir_path,current_checkpoint=current,**self.auth_args)
        self.assertEqual(f.http()[0],403)
        self.assertEqual(f.http(token=f.issue(jti="fresh-but-grant-revoked"))[0],403)
        self.assertEqual(f.http(token=f.issue(sub=lab.OTHER_SUB,jti="other-current"),body='{"route":"other"}')[0],200)

    def test_full_loss_and_recovery_requires_current_authority_feed_and_policy(self):
        f=self.f
        k,ck=token_bytes(32),token_bytes(32)
        store=RecoverableRouteStore(f.policy_dir,k,f.checkpoint_dir,ck)
        g=f.gateway(policy_store=store,policy_pin=initialize_risk_policies(store,f.routes))
        baseline=f.http(g)[1]["legacy_structured"]
        g.configure_route("own",expected_revision=1,mode="parallel_risk")
        self.assertTrue(f.http(g)[1]["shadow_rehearsal_complete"])
        g.configure_route("own",expected_revision=2,mode="candidate_text")
        f.sql("UPDATE scope_grant SET revoked=1 WHERE principal=?",(PRINCIPAL,))
        feed_cp=self.backup()
        authority_cp=self.authority()
        for p in (f.feed_path,f.dir_path,store.path):
            p.unlink()
        self.assertEqual(f.http(g)[0],403)
        start=perf_counter()
        restore_feed(self.feed_archive,f.feed_path,checkpoint=feed_cp,**self.feed_args)
        rebuild_directory(self.authority_archive,f.dir_path,current_checkpoint=authority_cp,**self.auth_args)
        pin=recover_risk_policies(store,f.routes,restore_missing=True)
        restored=f.gateway(policy_store=store,policy_pin=pin)
        # Rotate the trusted lab key at recovery; old tokens never regain access.
        f.keys=(VerificationKey("b",f.key_b.public_key()),)
        denied=f.http(restored)
        self.assertEqual(denied[0],403)
        self.assertEqual(f.http(restored,token=f.issue(key=f.key_b,kid="b",jti="new-denied"))[0],403)
        fresh=f.issue(key=f.key_b,kid="b",sub=lab.OTHER_SUB,jti="new-other")
        status,result=f.http(restored,token=fresh,body='{"route":"other"}')
        recovery_ms=round((perf_counter()-start)*1000,2)
        self.assertEqual((status,result["counts"]["accepted"]),(200,5))
        restored.configure_route("own",expected_revision=3,mode="legacy_structured")
        self.assertEqual(f.http(restored,token=f.issue(key=f.key_b,kid="b"))[0],403)
        # Explicit fresh authority change only, not restoration of a historical grant.
        f.sql("UPDATE scope_grant SET revoked=0 WHERE principal=?",(PRINCIPAL,))
        self.assertEqual(f.http(restored,token=f.issue(key=f.key_b,kid="b",jti="new-authorized"))[1]["legacy_structured"],baseline)
        print("ESTIBAQ_RECOVERY_DRILL",json.dumps(dict(local_ms=recovery_ms,synthetic_complaints=20,
            independent_principals=2,policy_rollback_revision=4,old_tokens_denied=True,revoked_grant_denied=True)))

    def test_tamper_wrong_key_scope_generation_and_purpose_fail_closed(self):
        cp=self.backup()
        target=self.root/"recovered.sqlite"
        raw=self.feed_archive.read_bytes()
        for params in (
            {"key":token_bytes(32)},{"deployment":"synthetic-other"},
            {"scopes":(OWN,)},{"checkpoint":Checkpoint(2,cp.pin)},
            {"checkpoint":Checkpoint(1,"0"*64)}):
            args=self.feed_args | {"checkpoint":cp} | params
            with self.assertRaises(Exception):
                restore_feed(self.feed_archive,target,**args)
            self.assertFalse(target.exists())
        self.feed_archive.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        with self.assertRaises(ValueError):
            restore_feed(self.feed_archive,target,checkpoint=cp,**self.feed_args)
        self.assertFalse(target.exists())
        # Even a supplied digest for modified ciphertext cannot defeat AES-GCM.
        forged_pin=hashlib.sha256(self.feed_archive.read_bytes()).hexdigest()
        with self.assertRaises(InvalidTag):
            restore_feed(self.feed_archive,target,checkpoint=Checkpoint(1,forged_pin),**self.feed_args)
        self.assertFalse(target.exists())
        self.feed_archive.write_bytes(raw)
        with self.assertRaises(InvalidTag):
            rebuild_directory(self.feed_archive,target,current_checkpoint=cp,
                              **(self.auth_args | {"key":self.feed_key}))
        self.assertFalse(target.exists())

    def test_restore_never_overwrites_existing_file_or_sidecar_or_symlink(self):
        cp=self.backup()
        target=self.root/"no-overwrite.sqlite"
        target.write_bytes(b"existing")
        with self.assertRaises(ValueError):
            restore_feed(self.feed_archive,target,checkpoint=cp,**self.feed_args)
        self.assertEqual(target.read_bytes(),b"existing")
        target.unlink()
        sidecar=Path(str(target)+"-wal")
        sidecar.write_bytes(b"existing")
        with self.assertRaises(ValueError):
            restore_feed(self.feed_archive,target,checkpoint=cp,**self.feed_args)
        self.assertFalse(target.exists())
        sidecar.unlink()
        link=self.root/"link.enc"
        link.symlink_to(self.feed_archive)
        with self.assertRaises(OSError):
            restore_feed(link,target,checkpoint=cp,**self.feed_args)
        self.assertFalse(target.exists())
        with self.assertRaises(ValueError):
            snapshot_feed(self.f.feed_path,self.feed_archive,generation=2,**self.feed_args)
        self.assertTrue(self.feed_archive.exists())

    def test_source_invalid_selected_record_and_authority_outside_manifest_refuse_backup(self):
        with closing(sqlite3.connect(self.f.feed_path)) as db,db:
            insert_rows(db,OWN,tuple(dict(r,is_test=False) for r in complaints(OWN)))
        with self.assertRaises(ValueError):
            self.backup()
        self.assertFalse(self.feed_archive.exists())
        self.f.sql("INSERT INTO membership VALUES (?,?,?,?,0)",
                   (PRINCIPAL,"pilot-demo-unlisted",'["analyst"]',(NOW+timedelta(days=1)).isoformat()))
        with self.assertRaises(ValueError):
            self.authority()
        self.assertFalse(self.authority_archive.exists())

    def test_current_authority_absent_or_wrong_checkpoint_never_opens_path(self):
        cp=self.authority()
        target=self.root/"lost-directory.sqlite"
        self.authority_archive.unlink()
        with self.assertRaises(OSError):
            rebuild_directory(self.authority_archive,target,current_checkpoint=cp,**self.auth_args)
        self.assertFalse(target.exists())
        with self.assertRaises(ValueError):
            rebuild_directory(self.authority_archive,target,current_checkpoint=None,**self.auth_args)
        self.assertFalse(target.exists())


def certificate(root,name,key,issuer_cert,issuer_key,*,ca=False,server=False,client=False):
    now=datetime.now(timezone.utc)
    subject=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,name)])
    builder=(x509.CertificateBuilder().subject_name(subject)
             .issuer_name(subject if issuer_cert is None else issuer_cert.subject)
             .public_key(key.public_key()).serial_number(x509.random_serial_number())
             .not_valid_before(now-timedelta(minutes=5)).not_valid_after(now+timedelta(hours=1))
             .add_extension(x509.BasicConstraints(ca=ca,path_length=0 if ca else None),critical=True)
             .add_extension(x509.KeyUsage(digital_signature=True,content_commitment=False,
                 key_encipherment=not ca,data_encipherment=False,key_agreement=False,
                 key_cert_sign=ca,crl_sign=ca,encipher_only=False,decipher_only=False),critical=True))
    if server:
        builder=builder.add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip_address("127.0.0.1"))]),False)
    if server or client:
        builder=builder.add_extension(x509.ExtendedKeyUsage(
            [ExtendedKeyUsageOID.SERVER_AUTH if server else ExtendedKeyUsageOID.CLIENT_AUTH]),False)
    cert=builder.sign(issuer_key or key,hashes.SHA256())
    certfile=root/(name+".pem")
    keyfile=root/(name+".key")
    certfile.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    fd=os.open(keyfile,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"wb") as f:
        f.write(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                 serialization.NoEncryption()))
    return cert,certfile,keyfile


class InstitutionalTLSTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        lab.InstitutionalLabTests.setUpClass()

    def setUp(self):
        f=lab.InstitutionalLabTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.f=f
        root=Path(f.tmp.name)
        ca_key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        ca,self.ca,_=certificate(root,"lab-ca",ca_key,None,None,ca=True)
        server_key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        _,self.srv,self.srv_key=certificate(root,"lab-server",server_key,ca,ca_key,server=True)
        _,self.client,self.client_key=certificate(root,"lab-client",rsa.generate_private_key(
            public_exponent=65537,key_size=2048),ca,ca_key,client=True)
        bad_key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        bad,self.bad_ca,_=certificate(root,"wrong-ca",bad_key,None,None,ca=True)
        _,self.bad_client,self.bad_client_key=certificate(root,"wrong-client",rsa.generate_private_key(
            public_exponent=65537,key_size=2048),bad,bad_key,client=True)

    def context(self,*,client=True,bad=False,trust=True):
        context=ssl.create_default_context(cafile=self.ca if trust else self.bad_ca)
        context.minimum_version=ssl.TLSVersion.TLSv1_2
        if client:
            context.load_cert_chain(self.bad_client if bad else self.client,self.bad_client_key if bad else self.client_key)
        return context

    def request(self,context,token,route="own",hostname="127.0.0.1"):
        with institutional_tls_server(self.f.g,certificate=self.srv,private_key=self.srv_key,client_ca=self.ca) as server:
            worker=Thread(target=server.serve_forever,kwargs={"poll_interval":.01},daemon=True)
            worker.start()
            conn=HTTPSConnection(hostname,server.server_port,context=context,timeout=4)
            try:
                conn.connect()
                protocol=conn.sock.version()
                conn.request("POST","/review",json.dumps({"route":route}),{
                    "Authorization":"Bearer "+token,"Content-Type":"application/json"})
                response=conn.getresponse()
                self.assertEqual(response.getheader("Cache-Control"),"no-store")
                return response.status,json.loads(response.read()),protocol
            finally:
                conn.close()
                server.shutdown()
                worker.join(4)

    def test_mtls_real_https_and_signed_token_still_required(self):
        status,report,protocol=self.request(self.context(),self.f.token)
        self.assertEqual(status,200)
        self.assertEqual(report["counts"]["accepted"],5)
        self.assertIn(protocol,("TLSv1.2","TLSv1.3"))
        self.assertEqual(self.request(self.context(),"invalid")[0],403)
        self.assertEqual(self.request(self.context(),self.f.token,route="other")[0],403)
        self.assertEqual(self.f.reads,[OWN])
        print("ESTIBAQ_MTLS_DRILL",protocol,"mutual_certificates_and_jwt")

    def test_missing_client_untrusted_client_untrusted_server_and_wrong_hostname(self):
        for context,host in ((self.context(client=False),"127.0.0.1"),
                             (self.context(bad=True),"127.0.0.1"),
                             (self.context(trust=False),"127.0.0.1"),
                             (self.context(),"localhost")):
            with self.assertRaises((ssl.SSLError,OSError)):
                self.request(context,self.f.token,hostname=host)
        self.assertEqual(self.f.reads,[])

    def test_plaintext_cannot_bypass_tls(self):
        with institutional_tls_server(self.f.g,certificate=self.srv,private_key=self.srv_key,client_ca=self.ca) as server:
            worker=Thread(target=server.serve_forever,kwargs={"poll_interval":.01},daemon=True)
            worker.start()
            try:
                with socket.create_connection(("127.0.0.1",server.server_port),timeout=4) as conn:
                    conn.sendall(b"GET /review HTTP/1.0\r\n\r\n")
                    try:
                        raw=conn.recv(1024)
                    except OSError:
                        raw=b""
                    self.assertNotIn(b"HTTP/",raw)
                self.assertEqual(self.f.reads,[])
            finally:
                server.shutdown()
                worker.join(4)


if __name__=="__main__":
    unittest.main()
