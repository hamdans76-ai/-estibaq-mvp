from dataclasses import dataclass
from datetime import datetime
@dataclass(frozen=True)
class Membership:
    principal: str
    tenant: str
    roles: frozenset
    expires_at: datetime
    revoked: bool = False

def resolve(records, principal, tenant, now):
    if not isinstance(now,datetime) or now.utcoffset() is None:
        return frozenset()
    matches=[r for r in records if isinstance(r,Membership) and r.principal==principal and r.tenant==tenant]
    if len(matches)!=1:
        return frozenset()
    r=matches[0]
    if r.revoked is not False or not isinstance(r.expires_at,datetime) or r.expires_at.utcoffset() is None or r.expires_at<=now or not isinstance(r.roles,frozenset):
        return frozenset()
    return r.roles.intersection({'analyst','viewer','model_reviewer'})
