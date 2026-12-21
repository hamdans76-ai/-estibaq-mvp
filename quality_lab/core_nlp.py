"""Conservative Saudi dialect rules; no calibrated model confidence."""
from quality_lab.hybrid import hybrid, normalize
import re

def analyze(text):
    if not isinstance(text,str) or not text.strip() or len(text)>2000:
        return {'sentiment':None,'status':'abstain'}
    t=normalize(text)
    if re.search(r'\b(لكن|بس|مع ذلك)\b',t):
        return {'sentiment':None,'status':'review_mixed'}
    # Review signals are hypotheses, not sentiment predictions.
    if re.search(r'\b(يا سلام|ما شاء الله|يعطيكم العافيه|يعطيكم العافية)\b',t) and re.search(r'\b(انتظر|ننتظر|تاخير|متاخر|ما وصل|ما رد|ساعات|ايام)\b',t):
        return {'sentiment':None,'status':'review_sarcasm'}
    if re.search(r'\b(الى متي|لين متي|كم مر[هة]|كل شوي|للحين|الي الحين)\b',t):
        return {'sentiment':None,'status':'review_implicit'}
    label=hybrid(t,None)
    return {'sentiment':label,'status':'rule_only' if label else 'abstain'}
