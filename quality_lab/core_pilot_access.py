"""Synthetic institutional pilot boundary; not an identity provider.

The caller supplies an already authenticated principal, trusted UTC time,
server-owned membership/registry/grant records, a scoped aggregate source,
and a trusted audit sink. No credentials, network, live database or customer data.
"""
from dataclasses import dataclass
from datetime import date, datetime, timezone
import hashlib
import hmac
import json
import re

from quality_lab.core_membership import resolve
from quality_lab.core_coverage_ledger import DailyEvidence
from quality_lab.core_pilot import DAYS, STRATUM, PilotPlan, SurveyDay, evaluate_pilot
from quality_lab.service_quality import Scope

PURPOSE = "synthetic_pilot_analysis"
ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}\Z")


@dataclass(frozen=True)
class PilotEntry:
    pilot_id: str
    revision: int
    plan: PilotPlan
    enabled: bool = True


@dataclass(frozen=True)
class PilotGrant:
    principal: str
    pilot_id: str
    binding: str
    not_before: datetime
    expires_at: datetime
    purpose: str = PURPOSE
    revoked: bool = False


@dataclass(frozen=True)
class PilotBatch:
    coverage: tuple[DailyEvidence, ...]
    survey: tuple[SurveyDay, ...]
    synthetic: bool = True


def _identity(value):
    return isinstance(value,str) and 0 < len(value) <= 200 and value.strip() == value


def _aware(value):
    return isinstance(value,datetime) and value.utcoffset() is not None


def _pilot_id(value):
    return isinstance(value,str) and ID.fullmatch(value) is not None


def plan_binding(entry):
    """Canonical digest for exact trusted plan version; not a bearer token."""
    if (not isinstance(entry,PilotEntry) or not _pilot_id(entry.pilot_id)
            or type(entry.revision) is not int or not 1 <= entry.revision <= 10**9
            or not isinstance(entry.plan,PilotPlan) or entry.plan.synthetic is not True
            or not isinstance(entry.plan.scope,Scope)
            or not all(_identity(v) for v in (
                entry.plan.scope.tenant,entry.plan.scope.service,entry.plan.scope.channel))
            or type(entry.plan.start) is not date
            or not isinstance(entry.plan.strata,tuple) or not 2 <= len(entry.plan.strata) <= 20
            or any(not isinstance(s,str) or STRATUM.fullmatch(s) is None
                   for s in entry.plan.strata)
            or len(set(entry.plan.strata)) != len(entry.plan.strata)):
        raise ValueError("invalid pilot registry entry")
    plan=entry.plan
    payload=["estibaq-pilot-binding-v1",entry.pilot_id,entry.revision,
             plan.scope.tenant,plan.scope.service,plan.scope.channel,
             plan.start.isoformat(),DAYS,list(plan.strata),PURPOSE]
    return hashlib.sha256(json.dumps(payload,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()


def _authorized(principal,pilot_id,now,memberships,registry,grants):
    if not _identity(principal) or not _pilot_id(pilot_id):
        raise PermissionError("pilot access denied")
    entries=[e for e in registry if isinstance(e,PilotEntry) and e.pilot_id==pilot_id]
    if len(entries)!=1 or entries[0].enabled is not True:
        raise PermissionError("pilot access denied")
    entry=entries[0]
    try:
        binding=plan_binding(entry)
    except ValueError:
        raise PermissionError("pilot access denied") from None
    if "analyst" not in resolve(memberships,principal,entry.plan.scope.tenant,now):
        raise PermissionError("pilot access denied")
    matches=[g for g in grants if isinstance(g,PilotGrant) and
             g.principal==principal and g.pilot_id==pilot_id]
    if len(matches)!=1:
        raise PermissionError("pilot access denied")
    g=matches[0]
    if (g.revoked is not False or g.purpose!=PURPOSE or
            not isinstance(g.binding,str) or g.binding!=binding or
            not _aware(g.not_before) or not _aware(g.expires_at) or
            not g.not_before <= now < g.expires_at or
            now.astimezone(timezone.utc).date() < entry.plan.start):
        raise PermissionError("pilot access denied")
    return entry


def _validate_batch(batch,entry):
    """Provider must return only expected scoped synthetic aggregates."""
    if (not isinstance(batch,PilotBatch) or batch.synthetic is not True
            or type(batch.coverage) is not tuple or type(batch.survey) is not tuple
            or len(batch.coverage)>2*DAYS
            or len(batch.survey)>2*DAYS*len(entry.plan.strata)):
        raise ValueError("invalid scoped pilot batch")
    for rows,kind in ((batch.coverage,DailyEvidence),(batch.survey,SurveyDay)):
        for row in rows:
            # Strict boundary; unlike generic evaluator, do not silently ignore
            # an out-of-scope provider response.
            if (type(row) is not kind or row.scope!=entry.plan.scope
                    or row.synthetic is not True or type(row.day) is not date
                    or not 0 <= (row.day-entry.plan.start).days < 2*DAYS):
                raise ValueError("invalid scoped pilot batch")


def run_pilot_authorized(principal,pilot_id,now,*,memberships,registry,grants,
                         read_aggregates,audit_sink,audit_key):
    """Check fresh trusted records before any source read; return aggregates only.

    An audit attempt precedes authorization; authorization audit precedes the
    provider call. A failing audit sink prevents delivery. No audit body contains
    raw IDs, plan contents, aggregate values, evidence refs or exception text.
    Pseudonyms are reversible by key holders with ID guesses, not anonymization.
    """
    if not _aware(now) or not isinstance(audit_key,bytes) or len(audit_key)<32:
        raise ValueError("invalid trusted audit configuration")
    if not callable(read_aggregates) or not callable(audit_sink):
        raise ValueError("invalid trusted provider configuration")
    def token(domain,value):
        if not _identity(value):
            return None
        return hmac.new(audit_key,domain.encode()+b"\x00"+value.encode(),hashlib.sha256).hexdigest()
    event={"principal_token":token("pilot-actor-v1",principal),
           "pilot_token":token("pilot-id-v1",pilot_id),
           "timestamp":now.astimezone(timezone.utc).isoformat(),
           "action":PURPOSE}
    def audit(outcome):
        audit_sink(dict(event,outcome=outcome))
    audit("attempt")
    try:
        entry=_authorized(principal,pilot_id,now,memberships,registry,grants)
    except PermissionError:
        audit("denied")
        raise
    except Exception:
        audit("error")
        raise RuntimeError("pilot authorization failed") from None
    audit("authorized")
    try:
        # Entry and scope come from trusted registry, not request parameters.
        batch=read_aggregates(entry)
        _validate_batch(batch,entry)
        result=evaluate_pilot(entry.plan,batch.coverage,batch.survey,
                              now.astimezone(timezone.utc).date(),
                              tenant=entry.plan.scope.tenant,roles=frozenset({"analyst"}))
    except Exception:
        audit("error")
        raise RuntimeError("pilot read or measurement failed") from None
    audit("completed")
    return result
