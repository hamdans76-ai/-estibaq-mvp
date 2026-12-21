"""Synthetic advisory agent: no execution capability."""
from quality_lab.core_risk import assess

def propose(rows, tenant, roles, now):
    if not isinstance(roles, (set, frozenset)) or 'analyst' not in roles:
        return []
    result = assess(rows, tenant, now)
    return [dict(tenant=tenant, category=category, count=count, level=level,
                 action='review_evidence', status='pending_human_review')
            for category, count, level in result['patterns']]
