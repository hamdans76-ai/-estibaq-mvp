"""Ephemeral synthetic issuer for local onboarding demonstration and tests only."""
from datetime import datetime, timezone
from pathlib import Path
from secrets import token_bytes, token_hex
from tempfile import TemporaryDirectory

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from quality_lab.core_institutional_auth import VerificationKey
from quality_lab.core_onboarding import Onboarding, initialize, ISSUER, AUDIENCE, CLIENT, OPERATOR

OWNER="synthetic-owner"
ANALYST="synthetic-analyst"
APPROVER="synthetic-approver"
REVIEWER="synthetic-reviewer"
VIEWER="synthetic-viewer"
TENANT="pilot-demo-first"
SERVICE="delivery"
SOURCE="support-1"
PILOT="pilot-1"
IDENTITIES=(OWNER,ANALYST,APPROVER,REVIEWER,VIEWER)
TEXTS=("طلبي ما وصل","طلبي ما وصل","طلبي ما وصل","طلبي ما وصل","طلبي ما وصل")

class DemoLab:
    def __init__(self,clock=None,encoder=None):
        self.clock=clock or (lambda:datetime.now(timezone.utc))
        self.directory=TemporaryDirectory(prefix="estibaq-synthetic-")
        try:
            self.path=Path(self.directory.name)/"onboarding.sqlite"
            initialize(self.path)
            self.key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
            self.audit_key=token_bytes(32)
            self.api=self.reopen(encoder)
            for principal in IDENTITIES:
                self.api.register_identity(self.token(OPERATOR),principal)
        except Exception:
            self.close()
            raise

    def reopen(self,encoder=None):
        return Onboarding(self.path,keys=lambda:(VerificationKey("demo",self.key.public_key()),),
                          audit_key=self.audit_key,clock=self.clock,encoder=encoder)

    def restore_snapshot(self):
        """Synthetic SQLite backup to a separate file; not production disaster recovery."""
        import sqlite3
        from contextlib import closing
        target=self.path.with_name("restored.sqlite")
        if target.exists():
            raise ValueError("restore target already exists")
        target.touch(mode=0o600,exist_ok=False)
        with closing(sqlite3.connect(self.path)) as source, closing(sqlite3.connect(target)) as dest:
            source.backup(dest)
            if dest.execute("PRAGMA integrity_check").fetchall()!=[("ok",)]:
                raise RuntimeError("snapshot integrity failure")
            if dest.execute("PRAGMA foreign_key_check").fetchall():
                raise RuntimeError("snapshot foreign key failure")
        # Restored data is offline evidence only. Every read requires current
        # authorization in the original live lab; no restored write API is exposed.
        restored=Onboarding(target,keys=lambda:(VerificationKey("demo",self.key.public_key()),),
                          audit_key=self.audit_key,clock=self.clock)
        live=self.api
        class RecoveryView:
            def report(self,token,tenant,service):
                current=live.report(token,tenant,service)
                historical=restored.report(token,tenant,service)
                if current!=historical:
                    raise PermissionError("recovery report differs from live authorized view")
                return historical
            def source_scope(self,token,tenant,service):
                current=live.source_scope(token,tenant,service)
                historical=restored.source_scope(token,tenant,service)
                if current!=historical:
                    raise PermissionError("recovery scope differs from live authorized view")
                return historical
            def read_profile(self,token,tenant):
                current=live.read_profile(token,tenant)
                historical=restored.read_profile(token,tenant)
                if current!=historical:
                    raise PermissionError("recovery profile differs from live authorized view")
                return historical
        return RecoveryView()

    def token(self,principal,*,key=None,offset=0):
        stamp=int(self.clock().timestamp())+offset
        return jwt.encode(dict(iss=ISSUER,aud=AUDIENCE,client_id=CLIENT,sub=principal,
                    jti=token_hex(16),iat=stamp,nbf=stamp,exp=stamp+120),
                    key or self.key,algorithm="RS256",headers={"kid":"demo","typ":"at+jwt"})

    def close(self):
        self.directory.cleanup()

    def provision(self,tenant=TENANT,owner=OWNER,analyst=ANALYST,reviewer=REVIEWER):
        a=self.api;t=self.token
        a.create_org(t(OPERATOR),tenant,"منشأة افتراضية",owner)
        a.add_branch(t(owner),tenant,"branch-1","فرع تجريبي")
        a.save_profile(t(owner),tenant,"منشأة افتراضية","SA","food",1)
        a.set_branch_city(t(owner),tenant,"branch-1","الرياض")
        a.add_department(t(owner),tenant,"branch-1","dept-1","قسم العمليات")
        a.add_service(t(owner),tenant,"dept-1",SERVICE,"التوصيل")
        for principal,role in ((analyst,"analyst"),(APPROVER,"source_approver"),(reviewer,"reviewer"),(VIEWER,"viewer")):
            a.assign(t(owner),tenant,SERVICE,principal,role)
        a.register_source(t(owner),tenant,SERVICE,SOURCE,"support","الدعم التجريبي","synthetic-consent-1")

    def start(self,tenant=TENANT,owner=OWNER):
        self.api.approve_source(self.token(APPROVER),tenant,SERVICE,SOURCE)
        self.api.start_pilot(self.token(owner),tenant,SERVICE,PILOT,14)

def records(texts=TEXTS,start=0):
    return tuple(dict(id=f"case-{i}",author=f"synthetic-author-{i}",text=text,synthetic=True)
                 for i,text in enumerate(texts,start))
