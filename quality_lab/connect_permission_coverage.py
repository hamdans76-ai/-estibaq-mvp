"""Offline permission-aware coverage. No network or token handling."""
from quality_lab.connect_permission import readiness
from quality_lab.connect_coverage import summarize

def evaluate(targets, policies, grants, connections, *, tenant, roles, as_of):
    if not tenant or not isinstance(roles,(set,frozenset)) or "analyst" not in roles:
        raise PermissionError("scope denied")
    def index(rows,key,scoped=True):
        out={}
        for row in rows:
            if row.get("synthetic") is not True or (scoped and row.get("tenant")!=tenant):
                raise PermissionError("scope denied")
            k=row.get(key)
            if not isinstance(k,str) or not k or k in out:
                raise ValueError("invalid identity")
            out[k]=row
        return out
    t=index(targets,"account_id")
    p=index(policies,"provider",False)
    g=index(grants,"account_id")
    c=index(connections,"account_id")
    if (set(g)|set(c))-set(t):
        raise ValueError("unknown account")
    rows=[]
    permissions={}
    for k,target in t.items():
        provider=target.get("provider")
        policy=p.get(provider,dict(provider=provider,synthetic=True))
        grant=g.get(k,dict(tenant=tenant,synthetic=True,provider=provider,account_id=k))
        status=readiness(target,policy,grant,tenant=tenant,roles=roles,as_of=as_of)["state"]
        permissions[k]=status
        connection=c.get(k,dict(state="disconnected"))
        if status!="lab_ready":
            state="revoked" if status=="revoked" else "pending"
            sync=None
        else:
            state=connection["state"]
            sync=connection.get("last_sync")
        rows.append(dict(tenant=tenant,synthetic=True,channel=k,state=state,last_sync=sync))
    return dict(coverage=summarize(rows,tenant=tenant,roles=roles,as_of=as_of),
                permissions=permissions,network_allowed=False,release_authorized=False)
