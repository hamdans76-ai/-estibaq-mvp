"""Offline journey gate; no external calls or decision authorization."""
from quality_lab.connect_org_profile import reconcile_count
from quality_lab.connect_intake_readiness import readiness

def review_journey(profile,registry,coverage,*,tenant,roles):
    gate=readiness(registry,coverage,tenant=tenant,roles=roles)
    count=reconcile_count(profile,registry)
    issues=list(gate["issues"])
    if not count["match"]:
        issues.append("branch_count_mismatch")
    if profile.get("identity_verified") is not True:
        issues.append("identity_unverified")
    return dict(issues=issues, monitoring_mode="synthetic_review_only",
                recommendation_mode="withheld" if issues else "human_review_only",
                decision_authorized=False,release_authorized=False)
