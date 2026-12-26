"""Synthetic permission readiness only. Not OAuth, token storage or provider approval."""
from datetime import datetime

def readiness(target, provider, grant, *, tenant, roles, as_of):
    if not tenant or not isinstance(roles,(set,frozenset)) or "analyst" not in roles:
        raise PermissionError("scope denied")
    if not isinstance(as_of,datetime) or as_of.utcoffset() is None:
        raise ValueError("invalid clock")
    for row in (target,grant):
        if row.get("tenant")!=tenant or row.get("synthetic") is not True:
            raise PermissionError("scope denied")
    if provider.get("synthetic") is not True:
        raise ValueError("synthetic policy only")
    for key in ("provider","account_id"):
        if not isinstance(target.get(key),str) or not target[key] or grant.get(key)!=target[key]:
            raise ValueError("grant identity mismatch")
    if provider.get("provider")!=target["provider"]:
        raise ValueError("provider mismatch")
    required=target.get("capability")
    if not isinstance(required,str) or not required:
        raise ValueError("invalid capability")
    def capabilities(row):
        values=row.get("capabilities",[])
        if not isinstance(values,(list,tuple)) or any(not isinstance(v,str) or not v for v in values):
            raise ValueError("invalid capabilities")
        return set(values)
    allowed=capabilities(provider)
    granted=capabilities(grant)
    expires=grant.get("expires_at")
    if expires is not None and (not isinstance(expires,datetime) or expires.utcoffset() is None):
        raise ValueError("invalid expiry")
    if grant.get("revoked") is True:
        state="revoked"
    elif provider.get("commercial_approved") is not True or required not in allowed:
        state="provider_pending"
    elif grant.get("customer_approved") is not True:
        state="customer_pending"
    elif expires is None or expires<=as_of:
        state="expired"
    elif required not in granted:
        state="scope_missing"
    else:
        state="lab_ready"
    return dict(state=state,account_id=target["account_id"],capability=required,
                synthetic=True,network_allowed=False,release_authorized=False)
