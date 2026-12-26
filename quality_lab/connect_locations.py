"""Offline location registry; no external access or inferred customer location."""
def build_registry(cities, branches, accounts, *, tenant, roles):
    if not tenant or not isinstance(roles,(set,frozenset)) or "analyst" not in roles:
        raise PermissionError("scope denied")
    def index(rows):
        out={}
        for row in rows:
            if row.get("tenant")!=tenant or row.get("synthetic") is not True:
                raise PermissionError("scope denied")
            key=row.get("id")
            if not isinstance(key,str) or not key.strip() or key in out:
                raise ValueError("invalid identity")
            out[key]=dict(row)
        return out
    c,b,a=map(index,(cities,branches,accounts))
    for row in b.values():
        if row.get("city_id") not in c:
            raise ValueError("unknown city")
    for row in a.values():
        scope=row.get("scope")
        ids=row.get("branch_ids",[])
        if not isinstance(ids,(list,tuple)) or len(set(ids))!=len(ids) or any(i not in b for i in ids):
            raise ValueError("invalid branch mapping")
        if scope=="organization":
            valid=not ids and row.get("city_id") is None
        elif scope=="city":
            valid=not ids and row.get("city_id") in c
        elif scope in ("branch","shared"):
            valid=(len(ids)==1 if scope=="branch" else len(ids)>1) and row.get("city_id") is None
        else:
            valid=False
        if not valid:
            raise ValueError("invalid account scope")
        row["branch_ids"]=tuple(ids)
    return dict(tenant=tenant,cities=c,branches=b,accounts=a,synthetic=True)

def attribute(registry, signals, *, tenant, roles):
    if registry.get("tenant")!=tenant or not isinstance(roles,(set,frozenset)) or "analyst" not in roles:
        raise PermissionError("scope denied")
    out=[]
    seen=set()
    for s in signals:
        if s.get("tenant")!=tenant or s.get("synthetic") is not True:
            raise PermissionError("scope denied")
        account=s.get("account_id")
        source=s.get("source_id")
        if account not in registry["accounts"] or not isinstance(source,str) or not source:
            raise ValueError("invalid source")
        key=(account,source)
        if key in seen:
            raise ValueError("duplicate source; resolve before attribution")
        seen.add(key)
        a=registry["accounts"][account]
        branch=s.get("verified_branch_id")
        city=None
        if branch is not None:
            if branch not in registry["branches"]:
                raise ValueError("unknown branch")
            city=registry["branches"][branch]["city_id"]
            if (a["scope"] in ("branch","shared") and branch not in a["branch_ids"]) or (a["scope"]=="city" and city!=a["city_id"]):
                raise ValueError("attribution outside account scope")
        elif a["scope"]=="city":
            city=a["city_id"]
        out.append(dict(account_id=account,source_id=source,branch_id=branch,city_id=city,
                        attribution="verified_input" if branch else "city_scope" if city else "unassigned"))
    return out
