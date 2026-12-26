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


def reconcile(staged, existing, *, tenant, roles):
    """Exact source identity only; never merge by name or city."""
    if not tenant or not isinstance(roles,(set,frozenset)) or "owner" not in roles:
        raise PermissionError("owner required")
    by_source={}
    ids=set()
    for row in existing:
        if row.get("tenant")!=tenant or row.get("synthetic") is not True:
            raise PermissionError("scope denied")
        bid=row.get("id")
        if not isinstance(bid,str) or not bid or bid in ids:
            raise ValueError("invalid branch identity")
        ids.add(bid)
        key=row.get("source_key")
        if key is None:
            continue
        if not isinstance(key,(tuple,list)) or len(key)!=3 or any(not isinstance(v,str) or not v for v in key):
            raise ValueError("invalid source identity")
        key=tuple(key)
        if key in by_source:
            raise ValueError("ambiguous existing source")
        by_source[key]=bid
    result=[]
    for key,row in staged.items():
        if row.get("tenant")!=tenant or row.get("synthetic") is not True:
            raise PermissionError("scope denied")
        if key!=tuple(row[k] for k in ("provider","account_id","location_id")):
            raise ValueError("identity mismatch")
        bid=by_source.get(key)
        result.append(dict(source_key=key,existing_branch_id=bid,
                           state="existing_review" if bid else "new_review"))
    return dict(matches=result,registry_written=False,release_authorized=False)
