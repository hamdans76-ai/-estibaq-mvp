"""Synthetic operations package. No production configuration, model API or data.

CLI provisions only new isolated fixtures. Sidecars listen on Unix sockets,
gateway on TLS loopback, and backup/restore are explicit offline operations.
"""
import argparse
from collections import Counter,deque
from contextlib import closing
from datetime import datetime,timedelta,timezone
from http.client import HTTPSConnection
from ipaddress import ip_address
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import stat
from secrets import token_bytes
import sqlite3
import ssl
from time import monotonic,perf_counter

import jwt
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID,NameOID

from quality_lab.core_gradual_integration import IntegrationBatch,LegacyFeedback,record_digest
from quality_lab.core_institutional_auth import InstitutionalSessions,VerificationKey
from quality_lab.core_institutional_directory import DIRECTORY_SCHEMA
from quality_lab.core_institutional_recovery import (
    Checkpoint,snapshot_feed,checkpoint_current_authority,restore_feed,rebuild_directory)
from quality_lab.core_ops_services import RPC,RemoteDirectory,RemoteFeed,ROUTE_SCOPES,SCOPES,serve_sidecar
from quality_lab.core_review_gateway import (
    InstitutionalRiskGateway,RiskRoute,_Handler,institutional_tls_server)
from quality_lab.core_review_policy_store import _atomic_write,_canonical,_hex,_read_regular
from quality_lab.core_scoped_feed import SCHEMA

ISSUER="https://identity.estibaq-ops.invalid"
AUDIENCE="estibaq-ops"
CLIENT="estibaq-ops-review"
DEPLOYMENT="synthetic-ops-lab"
DIRS=("authority","source","auth-rpc","feed-rpc","gateway","client","run","vault","anchor","recovery-keys")
SUBJECTS=("synthetic-ops-subject-a","synthetic-ops-subject-b")
PRINCIPALS=("synthetic-ops-a","synthetic-ops-b")


def utc():
    return datetime.now(timezone.utc)


def _new(path,data):
    _atomic_write(path,data,True)


def _pem(key):
    return key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption())


def _certificate(key,name,issuer=None,issuer_key=None,*,ca=False,server=False):
    now=utc()
    subject=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,name)])
    b=(x509.CertificateBuilder().subject_name(subject).issuer_name(subject if issuer is None else issuer.subject)
       .public_key(key.public_key()).serial_number(x509.random_serial_number())
       .not_valid_before(now-timedelta(minutes=5)).not_valid_after(now+timedelta(days=1))
       .add_extension(x509.BasicConstraints(ca=ca,path_length=0 if ca else None),critical=True)
       .add_extension(x509.KeyUsage(digital_signature=True,content_commitment=False,
            key_encipherment=not ca,data_encipherment=False,key_agreement=False,key_cert_sign=ca,
            crl_sign=ca,encipher_only=False,decipher_only=False),critical=True))
    if not ca:
        b=b.add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH if server else
                            ExtendedKeyUsageOID.CLIENT_AUTH]),critical=False)
    if server:
        b=b.add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip_address("127.0.0.1"))]),False)
    return b.sign(issuer_key or key,hashes.SHA256())


def provision(root):
    root=Path(root)
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    for name in DIRS:
        path=root/name
        path.mkdir(mode=0o700,exist_ok=True)
        if path.is_symlink() or any(path.iterdir()):
            raise ValueError("provision only an empty isolated lab")
    for name in ("auth-rpc","feed-rpc"):
        _new(root/name/"capability",token_bytes(32))
    for name in ("feed","authority"):
        _new(root/"recovery-keys"/(name+".key"),token_bytes(32))
    _new(root/"gateway"/"audit.key",token_bytes(32))
    # Keep this named volume nonempty after provisioning so later mounts
    # cannot reinitialize an empty volume from image directory metadata.
    _new(root/"run"/"provisioned.json",_canonical({"synthetic":True,"deployment":DEPLOYMENT}))
    now=utc()
    start,end=(now-timedelta(days=1)).isoformat(),(now+timedelta(days=1)).isoformat()
    with closing(sqlite3.connect(root/"authority"/"directory.sqlite")) as db,db:
        db.executescript(DIRECTORY_SCHEMA)
        for subject,principal,scope in zip(SUBJECTS,PRINCIPALS,SCOPES):
            db.execute("INSERT INTO identity VALUES (?,?,1)",(subject,principal))
            db.execute("INSERT INTO membership VALUES (?,?,?,?,0)",(principal,scope.tenant,'["analyst"]',end))
            db.execute("INSERT INTO scope_grant VALUES (?,?,?,?,?,?,0)",(principal,scope.tenant,scope.service,scope.channel,start,end))
    with closing(sqlite3.connect(root/"source"/"feed.sqlite")) as db,db:
        db.executescript(SCHEMA)
        for scope in SCOPES:
            for i in range(5):
                payload=dict(tenant=scope.tenant,is_test=True,kind="complaint",source_type=scope.channel,
                             source_id=f"synthetic-{i}",text="طلبي ما وصل",sentiment="neutral",
                             category="delivery_delay",author_token=f"synthetic-author-{i}",
                             published_at=now.isoformat())
                db.execute("INSERT INTO complaint VALUES (?,?,?,?,?)",(scope.tenant,scope.service,scope.channel,1,
                           json.dumps(payload,ensure_ascii=False)))
    for p in (root/"source"/"feed.sqlite",root/"authority"/"directory.sqlite"):
        p.chmod(0o600)
    signer=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    _new(root/"client"/"issuer.key",_pem(signer))
    _new(root/"gateway"/"issuer.pub",signer.public_key().public_bytes(
        serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
    ca_key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    ca=_certificate(ca_key,"synthetic-ops-ca",ca=True)
    for folder,server in (("gateway",True),("client",False)):
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        cert=_certificate(key,"synthetic-ops-"+folder,ca,ca_key,server=server)
        _new(root/folder/"tls.key",_pem(key))
        _new(root/folder/"tls.pem",cert.public_bytes(serialization.Encoding.PEM))
        _new(root/folder/"ca.pem",ca.public_bytes(serialization.Encoding.PEM))


def sidecar(root,role,transport="unix"):
    root=Path(root)
    folder,rpc,db={"directory":("authority","auth-rpc","directory.sqlite"),
                   "feed":("source","feed-rpc","feed.sqlite")}[role]
    serve_sidecar(role,root/folder/db,root/rpc/"service.sock",root/rpc/"capability",transport)


class Metrics:
    """Fixed bounded counters, no identities, paths, raw queries or tokens."""
    def __init__(self,*,limit=20,window=1.,clock=monotonic):
        if type(limit) is not int or not 1<=limit<=200 or not .1<=window<=60:
            raise ValueError("invalid request limit")
        self.limit=limit
        self.window=window
        self.clock=clock
        self.recent=deque()
        self.responses=Counter()
        self.count=0
        self.total_ms=0.
        self.max_ms=0.
    def allow(self):
        now=self.clock()
        while self.recent and self.recent[0]<=now-self.window:
            self.recent.popleft()
        if len(self.recent)>=self.limit:
            return False
        self.recent.append(now)
        return True
    def record(self,status,elapsed):
        bucket=str(status) if status in (200,400,403,404,405,429,503) else "other"
        self.responses[bucket]+=1
        self.count+=1
        self.total_ms+=elapsed
        self.max_ms=max(self.max_ms,elapsed)
    def report(self):
        return dict(synthetic=True,requests=self.count,responses=dict(self.responses),
                    service_errors=self.responses["503"],rate_limited=self.responses["429"],
                    mean_ms=round(self.total_ms/max(self.count,1),3),max_ms=round(self.max_ms,3),
                    max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


class OpsHandler(_Handler):
    def do_POST(self):
        start=perf_counter()
        self._ops_status=503
        try:
            if not self.server.metrics.allow():
                self._reply(429,{"error":"request_limited"})
            else:
                super().do_POST()
        finally:
            self.server.metrics.record(self._ops_status,(perf_counter()-start)*1000)
            # Local operator file, not a request-accessible endpoint.
            try:
                _atomic_write(self.server.metrics_path,_canonical(self.server.metrics.report()),False)
            except OSError:
                # A failed metrics write is observable as missing/stale data;
                # the lab does not publish a replacement success record.
                self.server.metrics_write_failed=True
    def _reply(self,status,body):
        super()._reply(status,body)
        self._ops_status=status


def _audit_sink(path):
    def write(event):
        raw=_canonical(event)+b"\n"
        if len(raw)>4096:
            raise ValueError("invalid audit event")
        fd=os.open(path,os.O_WRONLY|os.O_APPEND|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        with os.fdopen(fd,"ab") as f:
            info=os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size+len(raw)>1024*1024:
                raise ValueError("lab audit full; offline rotation required")
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
    return write


def build_gateway(root,transport="unix"):
    root=Path(root)
    directory=RemoteDirectory(RPC(root/"auth-rpc"/"service.sock",root/"auth-rpc"/"capability",transport))
    feed=RemoteFeed(RPC(root/"feed-rpc"/"service.sock",root/"feed-rpc"/"capability",transport))
    public=serialization.load_pem_public_key((root/"gateway"/"issuer.pub").read_bytes())
    sessions=InstitutionalSessions(issuer=ISSUER,audience=AUDIENCE,client_id=CLIENT,
                    keys=lambda:(VerificationKey("lab",public),),directory=directory.identity)
    def provider(scope,roles):
        batch=feed(scope,roles)
        # Explicit fabricated legacy flags only. No hosted GPT inference.
        feedback=tuple(LegacyFeedback(scope,r["source_id"],record_digest(r),r["text"],"محايد",
                    8 if i==0 else 1,"خدمة المستفيدين","synthetic-cause","synthetic-action",None,i==0)
                    for i,r in enumerate(batch.rows))
        return IntegrationBatch(batch,feedback)
    routes=tuple(RiskRoute(alias,scope,provider) for alias,scope in ROUTE_SCOPES)
    return InstitutionalRiskGateway(sessions=sessions,routes=routes,clock=utc,
             authorization=directory.authorization,audit_sink=_audit_sink(root/"gateway"/"audit.jsonl"),
             audit_key=(root/"gateway"/"audit.key").read_bytes())


def gateway(root,limit=20,transport="unix",window=1.):
    root=Path(root)
    if json.loads(_read_regular(root/"run"/"provisioned.json",1024))!={"synthetic":True,"deployment":DEPLOYMENT}:
        raise ValueError("invalid isolated lab provisioning marker")
    g=build_gateway(root,transport)
    with institutional_tls_server(g,certificate=root/"gateway"/"tls.pem",
            private_key=root/"gateway"/"tls.key",client_ca=root/"gateway"/"ca.pem") as server:
        server.RequestHandlerClass=OpsHandler
        server.metrics=Metrics(limit=limit,window=window)
        server.metrics_path=root/"gateway"/"metrics.json"
        server.metrics_write_failed=False
        _new(root/"run"/"ready.json",_canonical({"port":server.server_port,"synthetic":True}))
        try:
            server.serve_forever(poll_interval=.05)
        finally:
            (root/"run"/"ready.json").unlink(missing_ok=True)


def issue(root,subject=SUBJECTS[0]):
    key=serialization.load_pem_private_key((Path(root)/"client"/"issuer.key").read_bytes(),None)
    stamp=int(utc().timestamp())
    return jwt.encode(dict(iss=ISSUER,aud=AUDIENCE,sub=subject,client_id=CLIENT,
                           jti=token_bytes(16).hex(),iat=stamp,nbf=stamp,exp=stamp+120),
                      key,algorithm="RS256",headers={"kid":"lab","typ":"at+jwt"})


def request(root,route="a",token=None):
    root=Path(root)
    port=json.loads(_read_regular(root/"run"/"ready.json",1024))["port"]
    context=ssl.create_default_context(cafile=root/"client"/"ca.pem")
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(root/"client"/"tls.pem",root/"client"/"tls.key")
    conn=HTTPSConnection("127.0.0.1",port,context=context,timeout=5)
    try:
        conn.connect()
        protocol=conn.sock.version()
        conn.request("POST","/review",json.dumps({"route":route}),
                {"Authorization":"Bearer "+(token if token is not None else issue(root)),
                 "Content-Type":"application/json"})
        r=conn.getresponse()
        return r.status,json.loads(r.read()),protocol
    finally:
        conn.close()


def health(root,transport="unix"):
    """Trusted operator-only dependency probe; never prints source data."""
    root=Path(root)
    states={}
    for role,folder,op in (("identity","auth-rpc","identity"),("source","feed-rpc","read")):
        try:
            rpc=RPC(root/folder/"service.sock",root/folder/"capability",transport)
            if op=="identity":
                RemoteDirectory(rpc).identity()
            else:
                RemoteFeed(rpc)(SCOPES[0],frozenset({"analyst"}))
            states[role]="available"
        except Exception:
            states[role]="unavailable"
    states["healthy"]=all(v=="available" for v in states.values())
    return states


def _keys(root):
    return [(root/"recovery-keys"/(n+".key")).read_bytes() for n in ("feed","authority")]


def _latest(root):
    generations=[]
    for path in (root/"anchor").glob("bundle-*.json"):
        suffix=path.stem.removeprefix("bundle-")
        if not suffix.isdecimal() or path.is_symlink():
            raise ValueError("invalid anchor state")
        generations.append(int(suffix))
    return max(generations,default=0)


def backup(root,generation):
    """One-shot offline coordinated snapshot. Keep returned pin separately."""
    root=Path(root)
    if type(generation) is not int or not 1<=generation<=10**9:
        raise ValueError("invalid backup generation")
    if generation<=_latest(root):
        raise ValueError("non-increasing backup generation")
    fkey,akey=_keys(root)
    feed=snapshot_feed(root/"source"/"feed.sqlite",root/"vault"/f"feed-{generation}.enc",
             deployment=DEPLOYMENT,scopes=SCOPES,generation=generation,key=fkey,now=utc())
    authority=checkpoint_current_authority(root/"authority"/"directory.sqlite",
             root/"vault"/f"authority-{generation}.enc",deployment=DEPLOYMENT,
             scopes=SCOPES,generation=generation,key=akey)
    if feed.generation!=authority.generation:
        raise ValueError("inconsistent backup generation")
    raw=_canonical(dict(generation=generation,feed=feed.pin,authority=authority.pin))
    _new(root/"anchor"/f"bundle-{generation}.json",raw)
    return hashlib.sha256(raw).hexdigest()


def restore(root,generation,current_pin):
    """Offline, explicitly pinned generation. Never restore over live files."""
    root=Path(root)
    if type(generation) is not int or not 1<=generation<=10**9 or not _hex(current_pin):
        raise ValueError("current authority pin required")
    if generation!=_latest(root):
        raise ValueError("only current locally recorded generation may be restored")
    raw=_read_regular(root/"anchor"/f"bundle-{generation}.json",1024)
    if not hashlib.sha256(raw).hexdigest()==current_pin:
        raise ValueError("bundle checkpoint mismatch")
    obj=json.loads(raw)
    if (set(obj)!={"generation","feed","authority"} or obj["generation"]!=generation
            or not _hex(obj["feed"]) or not _hex(obj["authority"]) or _canonical(obj)!=raw):
        raise ValueError("invalid bundle checkpoint")
    fkey,akey=_keys(root)
    feed=root/"source"/"feed.sqlite"
    authority=root/"authority"/"directory.sqlite"
    for p in (feed,authority):
        if any(os.path.lexists(str(p)+s) for s in ("","-wal","-shm","-journal")):
            raise ValueError("offline recovery requires absent databases")
    # Verify the CURRENT authority first; if source restore later fails,
    # operator must keep the lab stopped. No atomic multi-volume publish.
    rebuild_directory(root/"vault"/f"authority-{generation}.enc",authority,
            deployment=DEPLOYMENT,scopes=SCOPES,current_checkpoint=Checkpoint(generation,obj["authority"]),key=akey)
    restore_feed(root/"vault"/f"feed-{generation}.enc",feed,deployment=DEPLOYMENT,
            scopes=SCOPES,checkpoint=Checkpoint(generation,obj["feed"]),key=fkey,now=utc())


def smoke(root):
    a=request(root)
    b=request(root,"b",issue(root,SUBJECTS[1]))
    deny=request(root,"b")
    if ((a[0],b[0],deny[0])!=(200,200,403) or
            any(r[1]["counts"]["accepted"]!=5 for r in (a,b))):
        raise RuntimeError("synthetic service smoke failed")
    print("ESTIBAQ_OPS_SMOKE",json.dumps(dict(authorized=2,denied=1,tls=a[2],
                    synthetic=True,production_authorized=False)))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("command",choices=("provision","directory","feed","gateway","smoke","health","backup","restore"))
    p.add_argument("--root",required=True)
    p.add_argument("--limit",type=int,default=20)
    p.add_argument("--window",type=float,default=1.)
    p.add_argument("--transport",choices=("unix","tcp-test"),default="unix")
    p.add_argument("--generation",type=int)
    p.add_argument("--pin")
    args=p.parse_args()
    if args.command=="provision":
        provision(args.root)
    elif args.command in ("directory","feed","gateway"):
        def terminate(signum,frame):
            raise SystemExit(0)
        signal.signal(signal.SIGTERM,terminate)
        if args.command=="gateway":
            gateway(args.root,args.limit,args.transport,args.window)
        else:
            sidecar(args.root,args.command,args.transport)
    elif args.command=="smoke":
        smoke(args.root)
    elif args.command=="health":
        report=health(args.root,args.transport)
        print(json.dumps(report))
        if not report["healthy"]:
            raise SystemExit(1)
    elif args.command=="backup":
        print(backup(args.root,args.generation))
    else:
        restore(args.root,args.generation,args.pin)


if __name__=="__main__":
    main()
