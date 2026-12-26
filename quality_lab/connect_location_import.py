"""Synthetic import staging; never writes registry or calls providers."""
def stage(rows, *, tenant, roles):
    if not tenant or not isinstance(roles,(set,frozenset)) or "analyst" not in roles:
        raise PermissionError("scope denied")
    out={}
    for row in rows:
        if row.get("tenant")!=tenant or row.get("synthetic") is not True:
            raise PermissionError("scope denied")
        fields=("provider","account_id","location_id","name","city_id")
        if any(not isinstance(row.get(k),str) or not row[k].strip() for k in fields):
            raise ValueError("invalid location")
        key=tuple(row[k] for k in fields[:3])
        if key in out:
            raise ValueError("duplicate location")
        out[key]=dict(row)
    return out

def review(staged, decisions, *, tenant, roles, cities):
    if not tenant or not isinstance(roles,(set,frozenset)) or "owner" not in roles:
        raise PermissionError("owner required")
    accepted=[]
    seen=set()
    for key,row in staged.items():
        if row.get("tenant")!=tenant or row.get("synthetic") is not True:
            raise PermissionError("scope denied")
        if key!=tuple(row[k] for k in ("provider","account_id","location_id")):
            raise ValueError("identity mismatch")
    if set(decisions)-set(staged):
        raise ValueError("unknown candidate")
    for key,decision in decisions.items():
        if decision.get("accept") is not True:
            continue
        branch=decision.get("branch_id")
        city=decision.get("city_id")
        if not isinstance(branch,str) or not branch.strip() or branch in seen or city not in cities:
            raise ValueError("invalid branch mapping")
        seen.add(branch)
        accepted.append(dict(tenant=tenant,synthetic=True,id=branch,city_id=city,
                             name=staged[key]["name"],source_key=key))
    return dict(candidates=accepted,pending=len(staged)-len(decisions),
                registry_written=False,network_allowed=False,release_authorized=False)
