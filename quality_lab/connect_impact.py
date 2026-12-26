"""Descriptive intervention review; never authorizes incident closure."""
from datetime import date
from quality_lab.core_exposure_compare import compare_exposure

def assess(before,after,*,tenant,roles,intervention_day):
    comparison=compare_exposure(before,after,tenant=tenant,roles=roles)
    if type(intervention_day) is not date or before["snapshot"].end!=intervention_day:
        raise ValueError("intervention must align with period boundary")
    status="insufficient_exposure"
    if comparison["status"]=="descriptive_review_only":
        status={"decrease":"observed_improvement","increase":"observed_deterioration",
                "unchanged":"no_observed_change"}[comparison["rate_direction"]]
    return dict(status=status,comparison=comparison,synthetic=True,
                causality_established=False,closure_authorized=False,release_authorized=False)
