"""Conservative Saudi dialect rules; no calibrated model confidence."""
from quality_lab.hybrid import hybrid, normalize
import re

def analyze(text):
    if not isinstance(text,str) or not text.strip() or len(text)>2000:
        return {'sentiment':None,'status':'abstain'}
    t=normalize(text)
    if re.search(r'\b(لكن|بس|مع ذلك)\b',t):
        return {'sentiment':None,'status':'review_mixed'}
    label=hybrid(t,None)
    return {'sentiment':label,'status':'rule_only' if label else 'abstain'}
