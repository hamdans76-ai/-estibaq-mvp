"""Lab adapter; principal must originate from trusted authentication."""
from quality_lab.core_pipeline import run

def run_authorized(principal, tenant, membership_lookup, rows, documents, now, **options):
    if not isinstance(principal,str) or not principal.strip() or not isinstance(tenant,str) or not tenant.strip():
        raise PermissionError('identity and tenant required')
    roles=membership_lookup(principal,tenant)
    if not isinstance(roles,(set,frozenset)) or 'analyst' not in roles:
        raise PermissionError('membership denied')
    return run(rows,documents,tenant,frozenset(roles),now,**options)
