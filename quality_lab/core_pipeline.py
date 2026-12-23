"""Synthetic integration of six modules; no external calls."""
from itertools import islice
from quality_lab.core_alert_review import MAX_ROWS
from quality_lab.core_intake import deduplicate
from quality_lab.core_nlp import analyze
from quality_lab.core_cause import classify
from quality_lab.core_severity import assess_text
from quality_lab.core_knowledge import retrieve
from quality_lab.core_hybrid_retrieval import search
from quality_lab.core_risk import assess
from quality_lab.core_agents import propose
from quality_lab.service_quality import measure
from quality_lab.core_learning import evaluate_candidate
from quality_lab.core_incident_review import review_incidents
from quality_lab.core_dialect_issue import inspect_dialect
from quality_lab.core_dialect_v3 import inspect_dialect_v3
from quality_lab.core_resolution_review import inspect_request
from quality_lab.core_text_risk import review_text_risk, validate_scope

def run(rows, documents, tenant, roles, now, query='', snapshot=None, *, encoder=None, incident_review=False, incident_evidence_lookup=None, dialect_review=False, dialect_version="v2", resolution_review=False, text_risk_scope=None, text_risk_ledger=None, text_risk_end=None):
    if not isinstance(roles,(set,frozenset)) or 'analyst' not in roles:
        raise PermissionError('analyst required')
    if snapshot is not None and snapshot.scope.tenant != tenant:
        raise PermissionError('snapshot scope mismatch')
    if type(incident_review) is not bool or (incident_evidence_lookup is not None and not incident_review):
        raise ValueError('explicit incident review opt-in required')
    if type(dialect_review) is not bool:
        raise ValueError('explicit dialect review opt-in required')
    if dialect_version not in ("v2", "v3") or (not dialect_review and dialect_version != "v2"):
        raise ValueError('explicit dialect version opt-in required')
    if type(resolution_review) is not bool:
        raise ValueError('explicit resolution review opt-in required')
    if text_risk_scope is None and (text_risk_ledger is not None or text_risk_end is not None):
        raise ValueError('explicit text risk scope required')
    if text_risk_scope is not None:
        validate_scope(text_risk_scope,tenant,roles)
        if snapshot is not None and snapshot.scope != text_risk_scope:
            raise PermissionError('text risk snapshot scope mismatch')
        # Run on the original input so this review can detect exact-scope
        # conflicting source IDs rather than silently losing quarantined rows.
        # Bound materialization; never consume an unbounded iterator.
        rows=list(islice(rows,MAX_ROWS+1))
        if len(rows)>MAX_ROWS:
            raise ValueError('lab input bound exceeded')
        text_risk=review_text_risk(rows,text_risk_scope,now,tenant=tenant,roles=roles,
                                   ledger_rows=text_risk_ledger,weekly_end=text_risk_end)
    intake = deduplicate(rows,tenant)
    selected = intake['rows']
    result = {'synthetic':True, 'intake':{k:v for k,v in intake.items() if k!='rows'},
            'nlp':[analyze(r.get('text')) for r in selected],
            'complaint_review':[{'sentiment':analyze(r.get('text')), 'cause':classify(r.get('text')), 'severity':assess_text(r.get('text'))} for r in selected],
            'knowledge':retrieve(documents,query,tenant,roles) if encoder is None else search(documents,query,tenant,roles,encoder),
            'knowledge_mode':'lexical' if encoder is None else 'hybrid_experimental',
            'risk':assess(selected,tenant,now),
            'quality':measure(snapshot) if snapshot is not None else None,
            'agents':propose(selected,tenant,roles,now),
            'learning':'awaiting_reviewed_holdout'}
    if text_risk_scope is not None:
        result['text_risk_review'] = text_risk
    if incident_review:
        result['incident_review'] = review_incidents(selected, tenant, roles, encoder=encoder,
                                                     evidence_lookup=incident_evidence_lookup)
    if dialect_review:
        dialect_inspector = inspect_dialect_v3 if dialect_version == "v3" else inspect_dialect
        result['dialect_review'] = [dict(source_type=r['source_type'],source_id=r['source_id'],
                                         **dialect_inspector(r.get('text'))) for r in selected]
    if resolution_review:
        result['resolution_review'] = [dict(source_type=r['source_type'],source_id=r['source_id'],
                                            **inspect_request(r.get('text'))) for r in selected]
    return result

def candidate_gate(baseline,candidate,**evidence):
    return evaluate_candidate(baseline,candidate,**evidence)
