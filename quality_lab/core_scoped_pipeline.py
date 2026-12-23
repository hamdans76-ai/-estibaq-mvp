"""Opt-in synthetic scoped input adapter for legacy and text-risk pipelines.

Server supplies authenticated identity, current grants/membership, trusted UTC
time, local provider/encoder and audit. Strict provider contract, not a
production identity provider, database RLS substitute or commercial release.
"""
from dataclasses import dataclass
from datetime import date, datetime, timezone
import hashlib
import hmac
import json
from math import isfinite

from quality_lab.core_alert_review import MAX_ROWS, MAX_LEDGER
from quality_lab.core_coverage_ledger import DailyEvidence
from quality_lab.core_knowledge import Document
from quality_lab.core_membership import resolve
from quality_lab.core_pipeline import run
from quality_lab.core_text_risk import validate_scope
from quality_lab.service_quality import Scope, Snapshot

MAX_DOCUMENTS = 200
MAX_TEXT = 8000
MAX_AUTH = 1000
ROLES = frozenset({"analyst", "viewer", "model_reviewer"})
FIELDS = frozenset({"scope","tenant","is_test","kind","source_type","source_id",
                    "text","sentiment","category","author_token","published_at",
                    "urgency_score","evidence_status"})
REQUIRED = frozenset({"scope","tenant","is_test","kind","source_type","source_id",
                      "text","published_at"})


@dataclass(frozen=True)
class ScopeGrant:
    principal: str
    scope: Scope
    not_before: datetime
    expires_at: datetime
    revoked: bool = False


@dataclass(frozen=True)
class ScopedDocument:
    scope: Scope
    document: Document


@dataclass(frozen=True)
class ScopedBatch:
    scope: Scope
    rows: tuple
    documents: tuple
    snapshot: Snapshot | None = None
    ledger: tuple = ()
    synthetic: bool = True


def _id(v):
    return type(v) is str and 0 < len(v) <= 200 and v == v.strip()


def _aware(v):
    return isinstance(v, datetime) and v.utcoffset() is not None


def _scope(v):
    return (type(v) is Scope and all(_id(x) for x in (v.tenant,v.service,v.channel))
            and v.tenant.startswith("pilot-demo-"))


def _text(v):
    return type(v) is str and 0 < len(v) <= MAX_TEXT


def _authorize(principal, scope, now, memberships, grants):
    if not _id(principal) or not _scope(scope):
        raise PermissionError("scoped pipeline access denied")
    if (type(memberships) is not tuple or type(grants) is not tuple
            or max(len(memberships),len(grants)) > MAX_AUTH):
        raise ValueError("invalid trusted authorization snapshot")
    roles=resolve(memberships,principal,scope.tenant,now)
    validate_scope(scope,scope.tenant,roles)
    matches=[g for g in grants if type(g) is ScopeGrant and g.principal==principal and g.scope==scope]
    if len(matches)!=1:
        raise PermissionError("scoped pipeline access denied")
    g=matches[0]
    if (g.revoked is not False or not _aware(g.not_before) or not _aware(g.expires_at)
            or not g.not_before<=now<g.expires_at):
        raise PermissionError("scoped pipeline access denied")
    return roles


def _validate_batch(batch, scope, roles, now, weekly_end):
    if (type(batch) is not ScopedBatch or batch.scope!=scope or batch.synthetic is not True
            or type(batch.rows) is not tuple or len(batch.rows)>MAX_ROWS
            or type(batch.documents) is not tuple or len(batch.documents)>MAX_DOCUMENTS
            or type(batch.ledger) is not tuple or len(batch.ledger)>MAX_LEDGER):
        raise ValueError("invalid scoped batch")
    rows=[]
    for row in batch.rows:
        if (type(row) is not dict or not REQUIRED<=row.keys()<=FIELDS
                or row["scope"]!=scope or row["tenant"]!=scope.tenant
                or row["is_test"] is not True or row["kind"]!="complaint"
                or row["source_type"]!=scope.channel or not _id(row["source_id"])
                or not _text(row["text"]) or not _id(row["published_at"])):
            raise ValueError("invalid scoped complaint")
        for field in ("sentiment","category","author_token","evidence_status"):
            if row.get(field) is not None and not _id(row[field]):
                raise ValueError("invalid scoped complaint metadata")
        score=row.get("urgency_score")
        if score is not None and (type(score) not in (int,float) or not 0<=score<=10 or not isfinite(score)):
            raise ValueError("invalid scoped complaint score")
        # Only approved primitive fields and immutable Scope reach the engine.
        rows.append(dict(row))
    docs=[]
    for entry in batch.documents:
        if type(entry) is not ScopedDocument or entry.scope!=scope:
            raise ValueError("invalid scoped knowledge")
        d=entry.document
        if (type(d) is not Document or d.tenant!=scope.tenant or d.synthetic is not True
                or type(d.roles) is not frozenset or not d.roles or not d.roles<=ROLES
                or not d.roles.intersection(roles) or not _id(d.source) or not _text(d.text)):
            raise ValueError("invalid scoped knowledge")
        docs.append(d)
    snap=batch.snapshot
    if snap is not None:
        if (type(snap) is not Snapshot or snap.scope!=scope or snap.synthetic is not True
                or type(snap.start) is not date or type(snap.end) is not date
                or not snap.start<snap.end<=now.date() or type(snap.counts) is not dict
                or len(snap.counts)>6 or type(snap.coverage_confirmed) is not bool
                or any(type(v) is not tuple or len(v)!=2 or any(type(x) is not int for x in v)
                       for v in snap.counts.values())):
            raise ValueError("invalid scoped snapshot")
        snap=Snapshot(scope,snap.start,snap.end,dict(snap.counts),snap.coverage_confirmed,True)
    if weekly_end is None and batch.ledger:
        raise ValueError("weekly input not requested")
    for d in batch.ledger:
        if (type(d) is not DailyEvidence or d.scope!=scope or d.synthetic is not True
                or type(d.day) is not date or d.day>=weekly_end):
            raise ValueError("invalid scoped ledger")
    return rows,docs,snap


def scoped_run(principal, scope, now, *, memberships, grants, read_scoped,
               audit_sink, audit_key, query="", mode="structured", encoder=None,
               weekly_end=None, compare_dialect=False):
    """Require exact-scope authorization before source read; fail closed.

    Both modes use identical scope filtering. Text mode also exposes the
    review-only text-derived risk; legacy structured risk remains unchanged.
    Request-level evidence/encoder callbacks are not exposed to end users.
    """
    if (not _aware(now) or not isinstance(audit_key,bytes) or len(audit_key)<32
            or not callable(audit_sink) or not callable(read_scoped)
            or (encoder is not None and not callable(encoder))):
        raise ValueError("invalid trusted pipeline configuration")
    now=now.astimezone(timezone.utc)
    def token(domain,value):
        return hmac.new(audit_key,domain.encode()+b"\x00"+value.encode(),hashlib.sha256).hexdigest()
    event=dict(action="scoped_pipeline_access",timestamp=now.isoformat(),
               principal_token=token("principal-v1",principal) if _id(principal) else None,
               scope_token=token("scope-v1",json.dumps([scope.tenant,scope.service,scope.channel],
                                ensure_ascii=False,separators=(",",":"))) if _scope(scope) else None)
    def audit(outcome):
        audit_sink(dict(event,outcome=outcome))
    audit("attempt")
    try:
        roles=_authorize(principal,scope,now,memberships,grants)
    except PermissionError:
        audit("denied")
        raise PermissionError("scoped pipeline access denied") from None
    except Exception:
        audit("error")
        raise RuntimeError("scoped pipeline unavailable") from None
    audit("authorized")
    try:
        if (mode not in ("structured","text") or type(query) is not str or len(query)>MAX_TEXT
                or type(compare_dialect) is not bool
                or (weekly_end is not None and (mode!="text" or type(weekly_end) is not date
                                                or weekly_end>now.date()))):
            raise ValueError("invalid request options")
        batch=read_scoped(scope,roles)
        rows,docs,snap=_validate_batch(batch,scope,roles,now,weekly_end)
        options=dict(query=query,snapshot=snap,encoder=encoder,
                     dialect_review=compare_dialect,dialect_version="v3" if compare_dialect else "v2")
        if mode=="text":
            options.update(text_risk_scope=scope,text_risk_end=weekly_end,
                           text_risk_ledger=batch.ledger if weekly_end is not None else None)
        result=run(rows,docs,scope.tenant,roles,now,**options)
        # Neither mixed input totals nor exclusion counts belong in this response.
        result["intake"].pop("excluded",None)
        result["risk"].pop("excluded",None)
        result["scope_boundary"]="exact_scoped_provider_v1"
    except Exception:
        audit("error")
        raise RuntimeError("scoped pipeline unavailable") from None
    audit("completed")
    return result
