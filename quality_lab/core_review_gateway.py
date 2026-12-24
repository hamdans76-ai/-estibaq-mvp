"""Loopback-only synthetic review gateway; NOT an institutional identity provider.

A trusted lab operator issues short-lived opaque tokens out of band. No login,
external calls, production routes, persistent credentials, or automated alerts.
Current scope grants are checked before reading and again before delivery.
"""
from contextlib import contextmanager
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
from quality_lab.core_review_policy_store import PinnedRouteStore, REVIEW_MODES
from quality_lab.core_review_recovery import RecoverableRouteStore
from quality_lab.core_risk_runtime import RISK_MODES, execute_risk
from quality_lab.core_institutional_auth import InstitutionalSessions,token_syntax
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
    initial_mode: str = "parallel"


@dataclass(frozen=True)
class RoutePolicy:
    mode: str
    revision: int


def _review_projection(report,policy):
    # These are display choices over a read-only parallel fixture result, not
    # a switch of actual GPT inference, alert transport or persistence.
    if policy.mode=="parallel":
        return dict(report,review_mode=policy.mode,route_revision=policy.revision)
    return dict(policy="synthetic-legacy-view-v1",synthetic=True,
                status="legacy_view_only" if report["legacy_complete"] else "legacy_incomplete",
                review_mode=policy.mode,route_revision=policy.revision,
                production_switch_authorized=False,auto_alert=False,auto_escalation=False,
                accuracy_established=False,legacy_complete=report["legacy_complete"],
                counts={k:report["counts"][k] for k in
                        ("accepted","legacy_available","legacy_missing","known_legacy_warnings")},
                cases=[dict(record_token=c["record_token"],legacy=c["legacy"],
                            legacy_warning=c["legacy_warning"],legacy_available=c["legacy_available"],
                            legacy_review_required=c["legacy_warning"] is True or not c["legacy_available"])
                       for c in report["cases"]])


def _route_index(routes,*,route_type=ReviewRoute,modes=REVIEW_MODES):
    if type(routes) is not tuple or not 1<=len(routes)<=64:
        raise ValueError("invalid trusted routes")
    index={}
    for route in routes:
        if (type(route) is not route_type or type(route.alias) is not str
                or ROUTE.fullmatch(route.alias) is None or route.alias in index
                or not _scope(route.scope) or not callable(route.provider)
                or type(route.initial_mode) is not str or route.initial_mode not in modes):
            raise ValueError("invalid trusted route")
        index[route.alias]=route
    return index


def _binding(index):
    manifest=[[alias,r.scope.tenant,r.scope.service,r.scope.channel,r.initial_mode]
              for alias,r in sorted(index.items())]
    return hashlib.sha256(json.dumps(manifest,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()


def initialize_review_policies(store,routes):
    """Explicit trusted provisioning; retain returned pin outside the store."""
    if type(store) not in (PinnedRouteStore,RecoverableRouteStore):
        raise ValueError("invalid trusted policy store")
    index=_route_index(routes)
    return store.initialize(_binding(index),{a:[r.initial_mode,1] for a,r in index.items()})


def recover_review_policies(store,routes,*,restore_missing=False):
    """Explicit trusted local recovery only; never called by an HTTP request."""
    if type(store) is not RecoverableRouteStore:
        raise ValueError("invalid trusted recovery store")
    return store.recover(_binding(_route_index(routes)),restore_missing=restore_missing)


class ReviewGateway:
    """Server-owned routes and live authorization snapshots, read-only preview."""
    _modes=REVIEW_MODES
    _session_type=Sessions
    _bearer_syntax=staticmethod(lambda value: type(value) is str and TOKEN.fullmatch(value) is not None)
    _index=staticmethod(_route_index)
    _bind=staticmethod(_binding)
    def __init__(self,*,sessions,routes,clock,authorization,audit_sink,audit_key,
                 policy_store=None,policy_pin=None):
        if (type(sessions) is not self._session_type or type(routes) is not tuple or not 1<=len(routes)<=64
                or not all(callable(x) for x in (clock,authorization,audit_sink))
                or type(audit_key) is not bytes or len(audit_key)<32):
            raise ValueError("invalid trusted gateway configuration")
        index=self._index(routes)
        self._sessions=sessions
        self._routes=index
        self._store=policy_store
        self._policy_pin=policy_pin
        self._binding=self._bind(index)
        if policy_store is None:
            if policy_pin is not None:
                raise ValueError("policy pin without store")
            self._policies={a:RoutePolicy(r.initial_mode,1) for a,r in index.items()}
        else:
            if type(policy_store) not in (PinnedRouteStore,RecoverableRouteStore):
                raise ValueError("invalid trusted policy store")
            state=policy_store.read(policy_pin,self._binding)
            if set(state)!=set(index) or any(p[0] not in self._modes for p in state.values()):
                raise ValueError("route policy mismatch")
            self._policies={a:RoutePolicy(*entry) for a,entry in state.items()}
        # The trusted operator's config and the final HTTP write share this
        # lock. Audit callbacks are trusted and must not re-enter this gateway.
        self._policy_lock=Lock()
        self._clock=clock
        self._authorization=authorization
        self._audit=audit_sink
        self._key=audit_key

    def _check_state(self,state):
        if state!={a:[p.mode,p.revision] for a,p in self._policies.items()}:
            raise ValueError("route policy mismatch")

    @contextmanager
    def _policy_guard(self):
        if self._store is None:
            yield
        else:
            with self._store.guard(self._policy_pin,self._binding) as state:
                self._check_state(state)
                yield

    def policy_checkpoint(self):
        """Trusted operator must retain this pin independently after each change."""
        with self._policy_lock, self._policy_guard():
            if self._store is None:
                raise ValueError("persistent policy disabled")
            return self._policy_pin

    def configure_route(self,alias,*,expected_revision,mode):
        """Trusted local operator only. No HTTP configuration endpoint.

        Monotonic revision also prevents an ABA (parallel -> legacy -> parallel)
        from delivering an earlier response. Audit must succeed before change.
        """
        if (type(alias) is not str or alias not in self._routes
                or type(expected_revision) is not int or expected_revision<1
                or type(mode) is not str or mode not in self._modes):
            raise ValueError("invalid trusted route change")
        with self._policy_lock:
            with self._policy_guard():
                old=self._policies[alias]
            if old.revision!=expected_revision or old.mode==mode or old.revision>=10**9:
                raise ValueError("stale or invalid route change")
            self._validate_transition(alias,old,mode)
            new=RoutePolicy(mode,old.revision+1)
            scope=self._routes[alias].scope
            raw=json.dumps([scope.tenant,scope.service,scope.channel],separators=(",",":"),
                           ensure_ascii=False).encode()
            ref=hmac.new(self._key,b"loopback-config-scope-v1\x00"+raw,hashlib.sha256).hexdigest()
            self._audit(dict(action="loopback_route_change",timestamp=_utc(self._clock()).isoformat(),
                             scope_token=ref,previous_mode=old.mode,previous_revision=old.revision,
                             mode=new.mode,revision=new.revision,
                             outcome="intent_before_commit"))
            if self._store is not None:
                self._policy_pin=self._store.commit(self._policy_pin,self._binding,alias,expected_revision,mode)
            self._policies[alias]=new
            return new

    def _validate_transition(self,alias,old,mode):
        pass

    def _compute(self,principal,route,now,members,grants,policy):
        return parallel_review(principal,route.scope,now,memberships=members,grants=grants,
                           read_integrated=route.provider,audit_sink=self._audit,audit_key=self._key)

    def _project(self,result,policy):
        return _review_projection(result,policy)

    def _after_delivery(self,alias,result,policy):
        pass

    def _delivery_audit(self,principal,route,now,outcome):
        def pseudonym(domain,parts):
            raw=json.dumps(parts,separators=(",",":"),ensure_ascii=False).encode()
            return hmac.new(self._key,domain.encode()+b"\x00"+raw,hashlib.sha256).hexdigest()
        scope=route.scope
        self._audit(dict(action="loopback_review_delivery",timestamp=now.isoformat(),
                         principal_token=pseudonym("loopback-principal-v1",[principal]),
                         scope_token=pseudonym("loopback-scope-v1",[scope.tenant,scope.service,scope.channel]),
                         outcome=outcome))

    def review(self,token,alias,*,emit=None):
        if emit is not None and not callable(emit):
            raise ValueError("invalid trusted delivery callback")
        now=_utc(self._clock())
        principal=self._sessions.authenticate(token,now)
        route=self._routes.get(alias) if type(alias) is str else None
        if route is None:
            raise PermissionError("review denied")
        with self._policy_lock, self._policy_guard():
            policy=self._policies[alias]
        members,grants=self._authorization()
        first_roles=_authorize(principal,route.scope,now,members,grants)
        result=self._compute(principal,route,now,members,grants,policy)
        # A provider may complete after the session or grant expired, after
        # revocation, or after a role change. Do not return a previously built
        # result in that case. This narrows, not eliminates, TOCTOU: trusted
        # in-process snapshots and the final delivery are not a DB transaction.
        # Serialize final policy recheck and synchronous local HTTP write with
        # operator configuration. No model/provider work under this lock.
        with self._policy_lock, self._policy_guard():
            later=_utc(self._clock())
            try:
                if (self._policies[alias]!=policy or later<now
                        or self._sessions.authenticate(token,later)!=principal):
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
            projection=self._project(result,policy)
            # This means delivery authorized, not proof the client received it.
            self._delivery_audit(principal,route,later,"delivered")
            if emit is not None:
                emit(projection)
            self._after_delivery(alias,result,policy)
            return projection


@dataclass(frozen=True)
class RiskRoute:
    alias: str
    scope: object
    provider: object
    initial_mode: str = "legacy_structured"


def _risk_index(routes):
    # Start new routes on the older local adapter. No direct candidate bootstrap.
    return _route_index(routes,route_type=RiskRoute,modes={"legacy_structured"})


def _risk_binding(index):
    return hashlib.sha256(b"local-risk-execution-v1\x00"+bytes.fromhex(_binding(index))).hexdigest()


def initialize_risk_policies(store,routes):
    if type(store) not in (PinnedRouteStore,RecoverableRouteStore):
        raise ValueError("invalid trusted risk store")
    index=_risk_index(routes)
    return store.initialize(_risk_binding(index),{a:[r.initial_mode,1] for a,r in index.items()})


def recover_risk_policies(store,routes,*,restore_missing=False):
    if type(store) is not RecoverableRouteStore:
        raise ValueError("invalid trusted recovery store")
    return store.recover(_risk_binding(_risk_index(routes)),restore_missing=restore_missing)


class RiskGateway(ReviewGateway):
    """Lab-only actual local adapter selection, isolated from view switching."""
    _modes=RISK_MODES
    _index=staticmethod(_risk_index)
    _bind=staticmethod(_risk_binding)

    def __init__(self,**kwargs):
        super().__init__(**kwargs)
        self._shadow_verified={}

    def _validate_transition(self,alias,old,mode):
        if mode=="candidate_text" and (old.mode!="parallel_risk"
                or self._shadow_verified.get(alias)!=old.revision):
            raise ValueError("completed shadow rehearsal required")

    def _compute(self,principal,route,now,members,grants,policy):
        return execute_risk(principal,route.scope,now,memberships=members,grants=grants,
                            read_integrated=route.provider,audit_sink=self._audit,
                            audit_key=self._key,mode=policy.mode)

    def _project(self,result,policy):
        return dict(result,route_revision=policy.revision)

    def _after_delivery(self,alias,result,policy):
        if result["shadow_rehearsal_complete"] is True:
            self._shadow_verified[alias]=policy.revision
        else:
            self._shadow_verified.pop(alias,None)


class InstitutionalRiskGateway(RiskGateway):
    """Opt-in signed-token lab path; opaque and JWT profiles cannot mix."""
    _session_type=InstitutionalSessions
    _bearer_syntax=staticmethod(token_syntax)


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
                or not self.server.gateway._bearer_syntax(auth[0][7:])):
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
        started=False
        def emit(report):
            nonlocal started
            started=True
            self._reply(200,report)
        try:
            self.server.gateway.review(auth[0][7:],body["route"],emit=emit)
        except PermissionError:
            if not started:
                self._reply(403,{"error":"access_denied"})
        except Exception:
            # Do not send a second response if the first write failed.
            if not started:
                self._reply(503,{"error":"review_unavailable"})


def loopback_server(gateway):
    """Single-process ephemeral lab endpoint; cannot bind external interface."""
    if type(gateway) not in (ReviewGateway,RiskGateway,InstitutionalRiskGateway):
        raise ValueError("invalid trusted gateway")
    server=HTTPServer(("127.0.0.1",0),_Handler)
    server.gateway=gateway
    return server


def institutional_tls_server(gateway,*,certificate,private_key,client_ca):
    """Opt-in loopback mTLS transport using trusted operator-provisioned files.

    A client certificate must chain to the private lab CA and a valid signed
    access token is still required. Certificates identify transport clients,
    not individual users; the bearer is not cryptographically bound to them.
    No external listener or real organization is configured here.
    """
    import ssl
    if type(gateway) is not InstitutionalRiskGateway:
        raise ValueError("signed institutional gateway required")
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(certfile=certificate,keyfile=private_key)
    context.load_verify_locations(cafile=client_ca)
    context.verify_mode=ssl.CERT_REQUIRED

    class TLSLoopbackServer(HTTPServer):
        def get_request(self):
            sock,address=super().get_request()
            try:
                sock.settimeout(3)
                return context.wrap_socket(sock,server_side=True),address
            except (OSError,ValueError):
                sock.close()
                raise

    server=TLSLoopbackServer(("127.0.0.1",0),_Handler)
    server.gateway=gateway
    return server
