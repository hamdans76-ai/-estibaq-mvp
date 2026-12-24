"""Private synthetic-only service separation for the institutional operations lab.

Local Unix socket RPC. Each sidecar has a distinct random 32-byte capability
and private database mount. No client route can directly invoke these RPCs.
The OS/volume and operator are trusted; this is not a distributed IAM system.
"""
from contextlib import closing
from dataclasses import asdict
from datetime import datetime
import hmac
import json
import os
from pathlib import Path
import socket
import socketserver
import struct

from quality_lab.core_institutional_auth import Identity,IdentitySnapshot
from quality_lab.core_institutional_directory import SQLiteInstitutionalDirectory
from quality_lab.core_membership import Membership
from quality_lab.core_scoped_feed import SQLiteScopedFeed
from quality_lab.core_scoped_pipeline import (ScopeGrant,ScopedBatch,ScopedDocument,ROLES,_scope)
from quality_lab.core_knowledge import Document
from quality_lab.service_quality import Scope
from quality_lab.core_review_policy_store import _atomic_write,_canonical,_read_regular

MAX_FRAME=2*1024*1024
MAX_REQUEST=4096
TIMEOUT=2
SCOPES=(Scope("pilot-demo-ops-a","delivery","support"),Scope("pilot-demo-ops-b","delivery","support"))
ROUTE_SCOPES=tuple(zip(("a","b"),SCOPES))


def _unique(pairs):
    result={}
    for k,v in pairs:
        if k in result:
            raise ValueError("duplicate field")
        result[k]=v
    return result


def _read(sock,n):
    result=bytearray()
    while len(result)<n:
        chunk=sock.recv(n-len(result))
        if not chunk:
            raise ValueError("incomplete RPC frame")
        result.extend(chunk)
    return bytes(result)


def _recv(sock,limit):
    n=struct.unpack("!I",_read(sock,4))[0]
    if not 1<=n<=limit:
        raise ValueError("bounded RPC frame")
    obj=json.loads(_read(sock,n),object_pairs_hook=_unique)
    if type(obj) is not dict:
        raise ValueError("invalid RPC object")
    return obj


def _send(sock,obj,limit):
    raw=json.dumps(obj,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
    if not 1<=len(raw)<=limit:
        raise ValueError("bounded RPC frame")
    sock.sendall(struct.pack("!I",len(raw))+raw)


def _capability(path):
    with Path(path).open("rb") as f:
        cap=f.read(33)
    if len(cap)!=32:
        raise ValueError("invalid service capability")
    return cap.hex()


def _scope_list(s):
    return [s.tenant,s.service,s.channel]


def _scope_from(value):
    if type(value) is not list or len(value)!=3:
        raise ValueError("invalid RPC scope")
    scope=Scope(*value)
    if not _scope(scope) or scope not in SCOPES:
        raise ValueError("invalid RPC scope")
    return scope


def _roles(value):
    if type(value) is not list or any(type(r) is not str or r not in ROLES for r in value):
        raise ValueError("invalid RPC roles")
    if len(set(value))!=len(value) or "analyst" not in value:
        raise ValueError("invalid RPC roles")
    return frozenset(value)


def _directory_dispatch(directory,req):
    if set(req)!={"op","cap"}:
        raise ValueError("invalid directory request")
    if req["op"]=="identity":
        result=directory.identity()
        return dict(identities=[asdict(i) for i in result.identities],revoked=list(result.revoked_jtis))
    if req["op"]=="authorization":
        members,grants=directory.authorization()
        return dict(members=[dict(principal=m.principal,tenant=m.tenant,roles=sorted(m.roles),
                            expiry=m.expires_at.isoformat(),revoked=m.revoked) for m in members],
                    grants=[dict(principal=g.principal,scope=_scope_list(g.scope),
                            start=g.not_before.isoformat(),expiry=g.expires_at.isoformat(),
                            revoked=g.revoked) for g in grants])
    raise ValueError("invalid directory operation")


def _feed_dispatch(feed,req):
    if set(req)!={"op","cap","scope","roles"} or req["op"]!="read":
        raise ValueError("invalid feed request")
    scope=_scope_from(req["scope"])
    roles=_roles(req["roles"])
    result=feed(scope,roles)
    return dict(scope=_scope_list(scope),rows=[{k:v for k,v in r.items() if k!="scope"} for r in result.rows],
                documents=[dict(tenant=d.document.tenant,source=d.document.source,text=d.document.text,
                                roles=sorted(d.document.roles),synthetic=d.document.synthetic)
                           for d in result.documents])


class _RPCHandler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(TIMEOUT)
        try:
            req=_recv(self.request,MAX_REQUEST)
            if type(req.get("cap")) is not str or not hmac.compare_digest(req["cap"],self.server.capability):
                raise PermissionError("RPC denied")
            body=self.server.dispatch(req)
            _send(self.request,{"ok":True,"body":body},MAX_FRAME)
        except Exception:
            # Never expose a path, capability, payload or provider exception.
            try:
                _send(self.request,{"ok":False},MAX_FRAME)
            except OSError:
                pass


class _PrivateServer(socketserver.UnixStreamServer):
    request_queue_size=16
    def handle_error(self,request,client_address):
        return


class _LoopbackRPCServer(socketserver.TCPServer):
    request_queue_size=16
    def handle_error(self,request,client_address):
        return


def serve_sidecar(role,database,sock_path,cap_path,transport="unix"):
    if role=="directory":
        obj=SQLiteInstitutionalDirectory(database)
        def dispatch(req):
            return _directory_dispatch(obj,req)
    elif role=="feed":
        obj=SQLiteScopedFeed(database)
        def dispatch(req):
            return _feed_dispatch(obj,req)
    else:
        raise ValueError("invalid sidecar role")
    path=Path(sock_path)
    if os.path.lexists(path):
        raise ValueError("socket path already present; offline operator cleanup required")
    cap=_capability(cap_path)
    if transport=="unix":
        old=os.umask(0o177)
        try:
            server=_PrivateServer(str(path),_RPCHandler)
        finally:
            os.umask(old)
    elif transport=="tcp-test":
        server=_LoopbackRPCServer(("127.0.0.1",0),_RPCHandler)
    else:
        raise ValueError("invalid private transport")
    try:
        if transport=="unix":
            os.chmod(path,0o600)
        else:
            _atomic_write(path,_canonical({"port":server.server_address[1]}),True)
        server.capability=cap
        server.dispatch=dispatch
        server.serve_forever(poll_interval=.05)
    finally:
        server.server_close()
        path.unlink(missing_ok=True)


class RPC:
    def __init__(self,socket_path,capability_path,transport="unix"):
        if transport not in ("unix","tcp-test"):
            raise ValueError("invalid private transport")
        self.transport=transport
        self.path=str(socket_path)
        self.capability=_capability(capability_path)
    def call(self,op,**kwargs):
        try:
            if self.transport=="tcp-test":
                endpoint=json.loads(_read_regular(self.path,1024))
                port=endpoint.get("port")
                if set(endpoint)!={"port"} or type(port) is not int or not 1<=port<=65535:
                    raise ValueError("invalid loopback endpoint")
                family,address=socket.AF_INET,("127.0.0.1",port)
            else:
                family,address=socket.AF_UNIX,self.path
            with closing(socket.socket(family,socket.SOCK_STREAM)) as sock:
                sock.settimeout(TIMEOUT)
                sock.connect(address)
                _send(sock,dict(op=op,cap=self.capability,**kwargs),MAX_REQUEST)
                result=_recv(sock,MAX_FRAME)
            if set(result)!={"ok","body"} or result["ok"] is not True or type(result["body"]) is not dict:
                raise ValueError("RPC unavailable")
            return result["body"]
        except (OSError,ValueError,TypeError):
            raise RuntimeError("private service unavailable") from None


class RemoteDirectory:
    def __init__(self,rpc):
        self.rpc=rpc
    def identity(self):
        body=self.rpc.call("identity")
        if set(body)!={"identities","revoked"}:
            raise ValueError("invalid identity response")
        return IdentitySnapshot(tuple(Identity(**i) for i in body["identities"]),tuple(body["revoked"]))
    def authorization(self):
        body=self.rpc.call("authorization")
        if set(body)!={"members","grants"}:
            raise ValueError("invalid authorization response")
        members=tuple(Membership(m["principal"],m["tenant"],frozenset(m["roles"]),
                    datetime.fromisoformat(m["expiry"]),m["revoked"]) for m in body["members"])
        grants=tuple(ScopeGrant(g["principal"],_scope_from(g["scope"]),datetime.fromisoformat(g["start"]),
                    datetime.fromisoformat(g["expiry"]),g["revoked"]) for g in body["grants"])
        return members,grants


class RemoteFeed:
    def __init__(self,rpc):
        self.rpc=rpc
    def __call__(self,scope,roles):
        body=self.rpc.call("read",scope=_scope_list(scope),roles=sorted(roles))
        if set(body)!={"scope","rows","documents"} or _scope_from(body["scope"])!=scope:
            raise ValueError("invalid source response")
        if any(type(r) is not dict or "scope" in r for r in body["rows"]):
            raise ValueError("invalid source response")
        rows=tuple(dict(r,scope=scope) for r in body["rows"])
        docs=tuple(ScopedDocument(scope,Document(d["tenant"],d["source"],d["text"],
                    frozenset(d["roles"]),d["synthetic"])) for d in body["documents"])
        return ScopedBatch(scope,rows,docs)
