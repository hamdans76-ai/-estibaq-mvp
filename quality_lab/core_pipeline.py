"""Synthetic integration of six modules; no external calls."""
from quality_lab.core_intake import deduplicate
from quality_lab.core_nlp import analyze
from quality_lab.core_knowledge import retrieve
from quality_lab.core_risk import assess
from quality_lab.core_agents import propose
from quality_lab.service_quality import measure
from quality_lab.core_learning import evaluate_candidate

def run(rows, documents, tenant, roles, now, query='', snapshot=None):
    if not isinstance(roles,(set,frozenset)) or 'analyst' not in roles:
        raise PermissionError('analyst required')
    if snapshot is not None and snapshot.scope.tenant != tenant:
        raise PermissionError('snapshot scope mismatch')
    intake = deduplicate(rows,tenant)
    selected = intake['rows']
    return {'synthetic':True, 'intake':{k:v for k,v in intake.items() if k!='rows'},
            'nlp':[analyze(r.get('text')) for r in selected],
            'knowledge':retrieve(documents,query,tenant,roles),
            'risk':assess(selected,tenant,now),
            'quality':measure(snapshot) if snapshot is not None else None,
            'agents':propose(selected,tenant,roles,now),
            'learning':'awaiting_reviewed_holdout'}

def candidate_gate(baseline,candidate,**evidence):
    return evaluate_candidate(baseline,candidate,**evidence)
