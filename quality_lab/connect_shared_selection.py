"""Synthetic shared selection; historical records remain independent of active registry."""
def selection(registry,*,tenant,roles,city=None,branch=None,account=None):
    if registry.get("tenant")!=tenant or not isinstance(roles,(set,frozenset)) or "analyst" not in roles:
        raise PermissionError("scope denied")
    for key,value in (("cities",city),("branches",branch),("accounts",account)):
        if value is not None and value not in registry[key]:
            raise ValueError("unknown selection")
    if branch is not None:
        actual=registry["branches"][branch]["city_id"]
        if city is not None and city!=actual:
            raise ValueError("inconsistent city")
        city=actual
    if account is not None:
        a=registry["accounts"][account]
        if a["scope"]=="city" and city is not None and a["city_id"]!=city:
            raise ValueError("inconsistent account city")
        if a["scope"] in ("branch","shared"):
            ids=a["branch_ids"]
            if branch is not None and branch not in ids:
                raise ValueError("inconsistent account branch")
            if city is not None and not any(registry["branches"][k]["city_id"]==city for k in ids):
                raise ValueError("inconsistent account city")
    return dict(tenant=tenant,city=city,branch=branch,account=account,synthetic=True)

def matches_history(record,selected):
    if record.get("tenant")!=selected.get("tenant") or record.get("synthetic") is not True or selected.get("synthetic") is not True:
        raise PermissionError("scope denied")
    return all(selected[k] is None or selected[k]==record.get(k+"_id") for k in ("city","branch","account"))
