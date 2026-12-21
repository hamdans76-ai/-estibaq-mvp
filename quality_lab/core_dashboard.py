"""Synthetic dashboard view model; no database or deployment."""
from quality_lab.core_risk import assess

def dashboard_metrics(rows, tenant, now, covered_days=()):
    result = assess(rows, tenant, now, covered_days)
    return {**result, 'synthetic': True, 'coverage_confirmed': False if not covered_days else None}
