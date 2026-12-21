"""In-memory experimental registry; not production authorization or deployment."""
from dataclasses import dataclass, replace
from quality_lab.core_learning import evaluate_candidate

@dataclass(frozen=True)
class Registry:
    active: str
    previous: str = ''
    candidate: str = ''
    status: str = 'idle'
    audit: tuple = ()

def propose(state, version, baseline, metrics, **evidence):
    if not isinstance(version,str) or not version.strip() or version in (state.active,state.previous) or state.status=='pending_human_review':
        raise ValueError('invalid candidate')
    status=evaluate_candidate(baseline,metrics,**evidence)
    return replace(state,candidate=version,status=status,audit=state.audit+((version,status),))

def approve(state, version, reviewer, roles):
    if not isinstance(roles,(set,frozenset)) or 'model_reviewer' not in roles or not isinstance(reviewer,str) or not reviewer.strip():
        raise PermissionError('reviewer required')
    if state.status!='pending_human_review' or version!=state.candidate:
        raise ValueError('candidate not eligible')
    return replace(state,active=version,previous=state.active,candidate='',status='approved_lab',audit=state.audit+((version,'approved_lab',reviewer),))

def rollback(state, reviewer, roles):
    if not isinstance(roles,(set,frozenset)) or 'model_reviewer' not in roles or not isinstance(reviewer,str) or not reviewer.strip():
        raise PermissionError('reviewer required')
    if not state.previous:
        raise ValueError('no previous version')
    return replace(state,active=state.previous,previous='',candidate='',status='rolled_back',audit=state.audit+((state.active,'rolled_back',reviewer),))
