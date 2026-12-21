"""Text hints only; verified severity and alerts remain separate."""
import re
from quality_lab.hybrid import normalize

RULES=(
 ('safety',r'\b(اصابه|اصابة|حريق|تماس كهربائي|تسمم)\b'),
 ('financial',r'\b(خصم مكرر|سحب مرتين|انخصم مرتين)\b'),
 ('service_blocked',r'\b(ما اقدر ادخل|ما اقدر اسجل|الخدمه متوقفه|الخدمة متوقفة)\b'),
)
def assess_text(text):
    if not isinstance(text,str) or not text.strip() or len(text)>2000:
        return {'signals':[],'priority':'unknown','verified_severity':None}
    t=normalize(text)
    signals=[]
    for kind,pattern in RULES:
        match=re.search(pattern,t)
        if match:
            signals.append({'kind':kind,'evidence':match.group()})
    return {'signals':signals,'priority':'urgent_review' if any(s['kind']=='safety' for s in signals) else 'review' if signals else 'unknown','verified_severity':None}
