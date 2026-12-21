"""Conservative category hints, not verified root causes or risk alerts."""
import re
from quality_lab.hybrid import normalize

RULES={
    'delivery':r'\b(التوصيل|الشحن|الشحنه|الشحنة|المندوب)\b',
    'payment':r'\b(الدفع|خصم|انخصم|المبلغ|الفاتوره|الفاتورة)\b',
    'support':r'\b(الدعم|الموظف|خدمه العملاء|خدمة العملاء)\b',
    'technical':r'\b(التطبيق|الموقع|تسجيل الدخول|رمز التحقق)\b',
}
def classify(text):
    if not isinstance(text,str) or not text.strip() or len(text)>2000:
        return {'categories':[],'status':'abstain','root_cause':None}
    t=normalize(text)
    hits=[]
    for category,pattern in RULES.items():
        match=re.search(pattern,t)
        if match:
            hits.append({'category':category,'evidence':match.group()})
    return {'categories':hits,'status':'review_required' if hits else 'abstain','root_cause':None}
