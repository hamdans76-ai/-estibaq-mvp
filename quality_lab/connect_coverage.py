"""Offline channel coverage; not a measure of customer opinion coverage."""
from datetime import datetime, timedelta

def summarize(rows, *, tenant, roles, as_of, max_age=timedelta(hours=24)):
    if not isinstance(roles,(set,frozenset)) or "analyst" not in roles or not tenant:
        raise PermissionError("coverage access denied")
    if not isinstance(as_of,datetime) or as_of.utcoffset() is None or max_age <= timedelta(0):
        raise ValueError("invalid coverage time")
    seen=set()
    details=[]
    for row in rows:
        if row.get("tenant") != tenant:
            raise PermissionError("coverage scope mismatch")
        if row.get("synthetic") is not True:
            raise ValueError("synthetic only")
        channel=row["channel"]
        if not isinstance(channel,str) or not channel.strip() or channel in seen:
            raise ValueError("invalid or duplicate channel")
        seen.add(channel)
        state=row["state"]
        if state not in ("connected","pending","disconnected","revoked","error"):
            raise ValueError("invalid state")
        sync=row.get("last_sync")
        if sync is not None and (not isinstance(sync,datetime) or sync.utcoffset() is None or sync>as_of):
            raise ValueError("invalid sync time")
        fresh=state=="connected" and sync is not None and as_of-sync<=max_age
        details.append(dict(channel=channel,state=state,fresh=fresh,last_sync=sync))
    total=len(details)
    connected=sum(d["state"]=="connected" for d in details)
    fresh=sum(d["fresh"] for d in details)
    return dict(total=total,connected=connected,fresh=fresh,
                connected_fraction=connected/total if total else None,
                fresh_fraction=fresh/total if total else None,
                details=details,synthetic=True,release_authorized=False)


def scoped_snapshot(targets, signals, *, tenant, roles, as_of, branch=None, account=None):
    """Synthetic target inventory and observed signals; never infer safety from silence."""
    if not isinstance(roles,(set,frozenset)) or "analyst" not in roles or not tenant:
        raise PermissionError("coverage access denied")
    inventory={}
    for row in targets:
        if row.get("tenant")!=tenant or row.get("synthetic") is not True:
            raise PermissionError("target scope denied")
        key=tuple(row.get(k) for k in ("branch","account","channel"))
        if not all(isinstance(v,str) and v.strip() for v in key) or key in inventory:
            raise ValueError("invalid or duplicate target")
        inventory[key]=row
    selected={k:v for k,v in inventory.items() if (branch is None or k[0]==branch)
              and (account is None or k[1]==account)}
    coverage=summarize([dict(v,channel=str(k)) for k,v in selected.items()],
                       tenant=tenant,roles=roles,as_of=as_of)
    evidence=[]
    seen=set()
    for signal in signals:
        if signal.get("tenant")!=tenant or signal.get("synthetic") is not True:
            raise PermissionError("signal scope denied")
        key=tuple(signal.get(k) for k in ("branch","account","channel"))
        sid=signal.get("id")
        at=signal.get("available_at")
        if key not in inventory or not isinstance(sid,str) or not sid or sid in seen:
            raise ValueError("invalid signal identity")
        seen.add(sid)
        if not isinstance(at,datetime) or at.utcoffset() is None:
            raise ValueError("invalid signal time")
        if signal.get("severity") not in ("critical","review"):
            raise ValueError("invalid severity")
        if key in selected and at<=as_of:
            evidence.append(dict(id=sid,branch=key[0],account=key[1],channel=key[2],severity=signal["severity"]))
    risk=("urgent_review" if any(e["severity"]=="critical" for e in evidence) else
          "review" if evidence else "no_observed_signal")
    return dict(scope=dict(tenant=tenant,branch=branch,account=account,as_of=as_of),
                coverage=coverage,risk=risk,evidence=evidence,
                observation="complete_targets" if coverage["total"] and coverage["fresh"]==coverage["total"] else "limited",
                safety_established=False,auto_alert=False,release_authorized=False)
