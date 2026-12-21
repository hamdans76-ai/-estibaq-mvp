"""Lab review records; caller must supply authenticated reviewer context."""
from datetime import datetime
from quality_lab.core_eval_protocol import LABELS

def record(case, label, *, tenant, reviewer, roles, now, rights_confirmed):
    if not isinstance(roles,(set,frozenset)) or 'model_reviewer' not in roles:
        raise PermissionError('reviewer required')
    if not tenant or case.get('tenant') != tenant:
        raise PermissionError('tenant mismatch')
    if case.get('is_test') is not True:
        raise ValueError('lab only')
    if rights_confirmed is not True or label not in LABELS:
        raise ValueError('rights or label invalid')
    if not isinstance(now,datetime) or now.utcoffset() is None:
        raise ValueError('aware time required')
    if not all(isinstance(v,str) and v.strip() for v in [reviewer,*[case.get(k) for k in ('id','text','group_id','provenance')]]):
        raise ValueError('missing metadata')
    return {**{k:case[k] for k in ('id','text','group_id','provenance')},
            'tenant':tenant,'sentiment':label,'reviewer_id':reviewer,
            'reviewed':True,'rights_confirmed':True,'reviewed_at':now.isoformat(),
            'split':'training_only','is_test':True}
