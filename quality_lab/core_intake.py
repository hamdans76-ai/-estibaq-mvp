"""Synthetic-only intake; exact source IDs, conflicts quarantined."""
from collections import defaultdict


def deduplicate(rows, tenant):
    if not isinstance(tenant, str) or not tenant.strip():
        raise ValueError('tenant required')
    groups = defaultdict(list)
    excluded = 0
    for row in rows:
        if not isinstance(row, dict) or row.get('tenant') != tenant or row.get('is_test') is not True:
            excluded += 1
            continue
        key = (row.get('source_type'), row.get('source_id'))
        if not all(isinstance(v, str) and v.strip() for v in key):
            excluded += 1
            continue
        groups[key].append(row)
    accepted, conflicts, duplicates = [], [], 0
    for key, items in sorted(groups.items()):
        if any(item != items[0] for item in items[1:]):
            conflicts.append(key)
        else:
            accepted.append(dict(items[0]))
            duplicates += len(items)-1
    return dict(rows=accepted, conflicts=conflicts, duplicates=duplicates, excluded=excluded)
