"""Experimental decision policy; no model promotion or calibrated confidence."""
from quality_lab.core_nlp import analyze
LABELS=frozenset(('negative','neutral','positive'))

def decide(text, local_label, camel_label):
    rule=analyze(text)
    if rule['status'] in ('review_mixed','review_sarcasm','review_implicit'):
        return dict(sentiment=None,status=rule['status'],priority='high' if 'negative' in (local_label,camel_label) else 'normal')
    if not isinstance(text,str) or not text.strip() or len(text)>2000:
        return dict(sentiment=None,status='invalid_input',priority='normal')
    labels=(local_label,camel_label)
    priority='high' if 'negative' in (*labels,rule['sentiment']) else 'normal'
    if any(not isinstance(v,str) or v not in LABELS for v in labels):
        return dict(sentiment=None,status='review_missing_prediction',priority=priority)
    if local_label!=camel_label or rule['sentiment'] not in (None,local_label):
        return dict(sentiment=None,status='review_disagreement',priority=priority)
    return dict(sentiment=local_label,status='candidate_consensus',priority=priority)
