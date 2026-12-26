"""Offline bridge from reviewed candidates to geographic registry."""
from quality_lab.connect_locations import build_registry
from quality_lab.connect_permission_coverage import evaluate
from quality_lab.connect_location_snapshot import snapshot

def build_scope(cities, reviewed, accounts, targets, policies, grants, connections, *, tenant, roles, as_of):
    branches=reviewed["candidates"]
    ids={b["id"] for b in branches}
    selected=[]
    for a in accounts:
        if a.get("tenant")!=tenant or a.get("synthetic") is not True:
            raise PermissionError("scope denied")
        a=dict(a)
        if a["scope"] in ("branch","shared"):
            a["branch_ids"]=[k for k in a["branch_ids"] if k in ids]
            if not a["branch_ids"]:
                continue
            a["scope"]="branch" if len(a["branch_ids"])==1 else "shared"
        selected.append(a)
    registry=build_registry(cities,branches,selected,tenant=tenant,roles=roles)
    permitted=evaluate(targets,policies,grants,connections,tenant=tenant,roles=roles,as_of=as_of)
    if not set(registry["accounts"])<=set(permitted["permissions"]):
        raise ValueError("missing account target")
    effective=[]
    for d in permitted["coverage"]["details"]:
        k=d["channel"]
        if k not in registry["accounts"]:
            continue
        original=next((c for c in connections if c["account_id"]==k),{})
        effective.append(dict(tenant=tenant,synthetic=True,account_id=k,state=d["state"],
                              last_sync=original.get("last_sync") if permitted["permissions"][k]=="lab_ready" else None))
    return dict(registry=registry,connections=effective,permissions=permitted["permissions"],
                snapshot=snapshot(registry,effective,[],tenant=tenant,roles=roles,as_of=as_of),
                release_authorized=False)
