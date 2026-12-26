"""Synthetic onboarding readiness; never authorizes production or decisions."""
def readiness(registry, coverage, *, tenant, roles):
    if registry.get("tenant") != tenant or not isinstance(roles,(set,frozenset)) or "analyst" not in roles:
        raise PermissionError("scope denied")
    branches=registry["branches"]
    accounts=registry["accounts"]
    issues=[]
    if not branches:
        issues.append("no_branches")
    if not accounts:
        issues.append("no_accounts")
    if any(not isinstance(v.get("name"),str) or not v["name"].strip() for v in branches.values()):
        issues.append("missing_branch_name")
    total,connected,fresh=(coverage[k] for k in ("total","connected","fresh"))
    if any(type(v) is not int for v in (total,connected,fresh)) or not 0<=fresh<=connected<=total or total!=len(accounts):
        raise ValueError("inconsistent coverage")
    if connected<total:
        issues.append("incomplete_connection")
    if fresh<connected:
        issues.append("stale_connection")
    return dict(issues=issues, status="review_required" if issues else "lab_ready",
                branch_count=len(branches),account_count=total, fresh_count=fresh,
                decision_authorized=False,release_authorized=False)
