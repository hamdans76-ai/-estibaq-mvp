"""Synthetic geographic snapshot; shared accounts counted once."""
from quality_lab.connect_locations import attribute
from quality_lab.connect_coverage import summarize

def snapshot(registry, connections, signals, *, tenant, roles, as_of, city=None, branch=None, account=None):
    if registry.get("tenant")!=tenant or not isinstance(roles,(set,frozenset)) or "analyst" not in roles:
        raise PermissionError("scope denied")
    cities,branches,accounts=(registry[k] for k in ("cities","branches","accounts"))
    if city is not None and city not in cities or branch is not None and branch not in branches or account is not None and account not in accounts:
        raise ValueError("unknown scope")
    if branch is not None and city is not None and branches[branch]["city_id"]!=city:
        raise ValueError("inconsistent scope")
    selected={k for k,v in branches.items() if (city is None or v["city_id"]==city) and (branch is None or k==branch)}
    def relevant(a):
        if city is None and branch is None:
            return True
        if a["scope"]=="organization":
            return True
        if a["scope"]=="city":
            return any(branches[k]["city_id"]==a["city_id"] for k in selected)
        return bool(selected.intersection(a["branch_ids"]))
    ids={k for k,a in accounts.items() if relevant(a) and (account is None or k==account)}
    by_id={}
    for row in connections:
        k=row.get("account_id")
        if row.get("tenant")!=tenant or row.get("synthetic") is not True:
            raise PermissionError("scope denied")
        if k not in accounts or k in by_id:
            raise ValueError("invalid connection identity")
        by_id[k]=row
    coverage=summarize([dict(by_id.get(k,dict(tenant=tenant,synthetic=True,state="disconnected")),channel=k)
                        for k in sorted(ids)],tenant=tenant,roles=roles,as_of=as_of)
    signals=list(signals)
    attributed=attribute(registry,signals,tenant=tenant,roles=roles)
    evidence=[]
    unassigned=[]
    for raw,s in zip(signals,attributed):
        at=raw.get("available_at")
        if not hasattr(at,"utcoffset") or at.utcoffset() is None or raw.get("severity") not in ("critical","review"):
            raise ValueError("invalid signal")
        if at>as_of or s["account_id"] not in ids:
            continue
        item=dict(s,severity=raw["severity"])
        if branch is not None and s["branch_id"]!=branch or city is not None and s["city_id"]!=city:
            if s["branch_id"] is None and (s["city_id"] is None or city is None or s["city_id"]==city):
                unassigned.append(item)
            continue
        evidence.append(item)
    risk="urgent_review" if any(s["severity"]=="critical" for s in evidence) else "review" if evidence else "no_observed_signal"
    return dict(coverage=coverage,evidence=evidence,unassigned_context=unassigned,risk=risk,
                scope=dict(city=city,branch=branch,account=account,as_of=as_of),
                safety_established=False,release_authorized=False,auto_alert=False)
