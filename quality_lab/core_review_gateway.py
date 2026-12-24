"""Loopback-only synthetic review gateway; NOT an institutional identity provider.

A trusted lab operator issues short-lived opaque tokens out of band. No login,
external calls, production routes, persistent credentials, or automated alerts.
Current scope grants are checked before reading and again before delivery.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import re
import secrets
from threading import Lock

from quality_lab.core_gradual_integration import parallel_review
from quality_lab.core_scoped_pipeline import _authorize, _scope, _id

TOKEN = re.compile(r"[A-Za-z0-9_-]{43}\Z")
ROUTE = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
MAX_SESSIONS = 256
MAX_BODY = 4096
MAX_TTL = timedelta(minutes=5)


def _utc(now):
    if not isinstance(now,datetime) or now.utcoffset() is None:
        raise ValueError("invalid trusted time")
    return now.astimezone(timezone.utc)


class Sessions:
    """In-memory fixture registry. No request can create its own session.

    Store SHA-256 of a random 256-bit bearer secret, never the raw bearer.
    Read-only sessions may be used repeatedly until expiry or explicit revoke.
    This is not SSO, persistent session management, or proof of user identity.
    """
    def __init__(self):
        self._entries={}
        self._lock=Lock()

    @staticmethod
    def _digest(token):
        if type(token) is not str or TOKEN.fullmatch(token) is None:
            raise PermissionError("session denied")
        return hashlib.sha256(token.encode("ascii")).digest()

    def issue(self,principal,now,*,ttl=MAX_TTL):
        now=_utc(now)
        if not _id(principal) or not isinstance(ttl,timedelta) or not timedelta(0)<ttl<=MAX_TTL:
            raise ValueError("invalid trusted session")
        with self._lock:
            self._entries={k:v for k,v in self._entries.items() if v[2]>now}
            if len(self._entries)>=MAX_SESSIONS:
                raise RuntimeError("session capacity")
            token=secrets.token_urlsafe(32)
            key=self._digest(token)
            if key in self._entries:
                raise RuntimeError("session collision")
            self._entries[key]=(principal,now,now+ttl)
        return token

    def authenticate(self,token,now):
        now=_utc(now)
        key=self._digest(token)
        with self._lock:
            entry=self._entries.get(key)
        if entry is None or not entry[1]<=now<entry[2]:
            raise PermissionError("session denied")
        return entry[0]

    def revoke(self,token):
        key=self._digest(token)
        with self._lock:
            self._entries.pop(key,None)


@dataclass(frozen=True)
class ReviewRoute:
    alias: str
    scope: object
    provider: object


class ReviewGateway:
    """Server-owned routes and live authorization snapshots, read-only preview."""
    def __init__(self,*,sessions,routes,clock,authorization,audit_sink,audit_key):
        if (type(sessions) is not Sessions or type(routes) is not tuple or not 1<=len(routes)<=64
                or not all(callable(x) for x in (clock,authorization,audit_sink))
                or type(audit_key) is not bytes or len(audit_key)<32):
            raise ValueError("invalid trusted gateway configuration")
        index={}
        for route in routes:
            if (type(route) is not ReviewRoute or type(route.alias) is not str
                    or ROUTE.fullmatch(route.alias) is None or route.alias in index
                    or not _scope(route.scope) or not callable(route.provider)):
                raise ValueError("invalid trusted route")
            index[route.alias]=route
        self._sessions=sessions
        self._routes=index
        self._clock=clock
        self._authorization=authorization
        self._audit=audit_sink
        self._key=audit_key

    def _delivery_audit(self,principal,route,now,outcome):
        def pseudonym(domain,parts):
            raw=json.dumps(parts,separators=(",",":"),ensure_ascii=False).encode()
            return hmac.new(self._key,domain.encode()+b"\x00"+raw,hashlib.sha256).hexdigest()
        scope=route.scope
        self._audit(dict(action="loopback_review_delivery",timestamp=now.isoformat(),
                         principal_token=pseudonym("loopback-principal-v1",[principal]),
                         scope_token=pseudonym("loopback-scope-v1",[scope.tenant,scope.service,scope.channel]),
                         outcome=outcome))

    def review(self,token,alias):
        now=_utc(self._clock())
        principal=self._sessions.authenticate(token,now)
        route=self._routes.get(alias) if type(alias) is str else None
        if route is None:
            raise PermissionError("review denied")
        members,grants=self._authorization()
        first_roles=_authorize(principal,route.scope,now,members,grants)
        result=parallel_review(principal,route.scope,now,memberships=members,grants=grants,
                       read_integrated=route.provider,audit_sink=self._audit,audit_key=self._key)
        # A provider may complete after the session or grant expired, after
        # revocation, or after a role change. Do not return a previously built
        # result in that case. This narrows, not eliminates, TOCTOU: trusted
        # in-process snapshots and the final delivery are not a DB transaction.
        later=_utc(self._clock())
        try:
            if later<now or self._sessions.authenticate(token,later)!=principal:
                raise PermissionError("review denied")
            current_members,current_grants=self._authorization()
            current_roles=_authorize(principal,route.scope,later,current_members,current_grants)
            if current_roles!=first_roles:
                raise PermissionError("review denied")
        except PermissionError:
            self._delivery_audit(principal,route,later,"denied")
            raise PermissionError("review denied") from None
        if (result.get("synthetic") is not True or any(result.get(k) is not False for k in
                ("production_switch_authorized","auto_alert","auto_escalation","accuracy_established"))):
            raise RuntimeError("review unavailable")
        self._delivery_audit(principal,route,later,"delivered")
        return result


def _unique_object(pairs):
    out={}
    for name,value in pairs:
        if name in out:
            raise ValueError("duplicate JSON key")
        out[name]=value
    return out


class _Handler(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.0"

    def setup(self):
        super().setup()
        self.connection.settimeout(3)

    def log_message(self,format,*args):
        # Neither request targets/headers nor provider exception text go to logs.
        return

    def _reply(self,status,body):
        data=json.dumps(body,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Connection","close")
        self.end_headers()
        self.wfile.write(data)
        self.close_connection=True

    def send_error(self,code,message=None,explain=None):
        self._reply(code,{"error":"request_rejected"})

    def do_GET(self):
        self._reply(405,{"error":"request_rejected"})

    def do_POST(self):
        if self.path!="/review":
            self._reply(404,{"error":"request_rejected"})
            return
        auth=self.headers.get_all("Authorization",[])
        if (len(auth)!=1 or not auth[0].startswith("Bearer ")
                or TOKEN.fullmatch(auth[0][7:]) is None):
            self._reply(403,{"error":"access_denied"})
            return
        length=self.headers.get_all("Content-Length",[])
        media=self.headers.get_all("Content-Type",[])
        if (self.headers.get_all("Transfer-Encoding",[]) or len(length)!=1
                or re.fullmatch(r"[0-9]{1,4}",length[0]) is None
                or not 1<=int(length[0])<=MAX_BODY
                or len(media)!=1 or media[0].lower()!="application/json"):
            self._reply(400,{"error":"request_rejected"})
            return
        try:
            raw=self.rfile.read(int(length[0]))
            if len(raw)!=int(length[0]):
                raise ValueError("incomplete request")
            body=json.loads(raw.decode("utf-8"),object_pairs_hook=_unique_object)
            if (type(body) is not dict or set(body)!={"route"} or type(body["route"]) is not str
                    or ROUTE.fullmatch(body["route"]) is None):
                raise ValueError("invalid request")
        except (ValueError,OSError,RecursionError):
            self._reply(400,{"error":"request_rejected"})
            return
        try:
            report=self.server.gateway.review(auth[0][7:],body["route"])
        except PermissionError:
            self._reply(403,{"error":"access_denied"})
            return
        except Exception:
            self._reply(503,{"error":"review_unavailable"})
            return
        self._reply(200,report)


def loopback_server(gateway):
    """Single-process ephemeral lab endpoint; cannot bind external interface."""
    if type(gateway) is not ReviewGateway:
        raise ValueError("invalid trusted gateway")
    server=HTTPServer(("127.0.0.1",0),_Handler)
    server.gateway=gateway
    return server
