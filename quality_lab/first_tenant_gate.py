"""Pilot acceptance checklist; evidence must be independently verified before use."""
REQUIRED=("persistent_profile","tenant_isolation","authenticated_roles","authorized_source",
          "input_quality","independent_language_evaluation","traceable_alerts","human_decision",
          "impact_review","security_audit","recovery_test","end_to_end","owner_consent")
def assess(checks):
    if not isinstance(checks,dict) or set(checks)-set(REQUIRED):
        raise ValueError("invalid checklist")
    missing=[k for k in REQUIRED if checks.get(k) is not True]
    return dict(missing=missing,checklist_complete=not missing,
                production_authorized=False,pilot_authorized=False)


def operational_review(checks):
    """Prepare a handoff checklist, never grant production or pilot access."""
    result=assess(checks)
    groups={
        "journey":("persistent_profile","input_quality","traceable_alerts","human_decision","impact_review","end_to_end"),
        "security":("tenant_isolation","authenticated_roles","security_audit","recovery_test"),
        "language":("independent_language_evaluation",),
        "consent":("authorized_source","owner_consent"),
    }
    return dict(result,groups={name:{"missing":[k for k in keys if k in result["missing"]],
                                  "checklist_complete":all(k not in result["missing"] for k in keys)}
                               for name,keys in groups.items()},
                evidence_verified=False,operational_status="review_required")
