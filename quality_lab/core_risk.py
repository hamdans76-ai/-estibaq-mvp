"""Synthetic intake-to-risk adapter; no production access."""
from quality_lab.core_intake import deduplicate
from qeu_monitoring import patterns, historical_alerts


def assess(rows, tenant, now, covered_days=()):
    if now.tzinfo is None:
        raise ValueError('timezone required')
    intake = deduplicate(rows, tenant)
    selected = intake['rows']
    return {'patterns': patterns(selected, now),
            'historical': historical_alerts(selected, covered_days, now),
            'accepted': len(selected), 'duplicates': intake['duplicates'],
            'excluded': intake['excluded'], 'conflicts': len(intake['conflicts'])}
