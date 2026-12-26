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
