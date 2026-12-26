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
