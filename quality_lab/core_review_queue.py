from quality_lab.core_consensus import decide
from quality_lab.core_severity import assess_text

def queue(cases):
    result=[]
    for case in cases:
        decision=decide(case.get('text'),case.get('local_label'),case.get('camel_label'))
        severity=assess_text(case.get('text'))
        if decision['status']=='candidate_consensus' and severity['priority']=='unknown':
            continue
        priority=0 if severity['priority']=='urgent_review' else 1 if decision['priority']=='high' or severity['priority']=='review' else 2
        result.append({'id':case['id'],'priority':priority,'reason':decision['status'],'severity_hint':severity['priority']})
    return sorted(result,key=lambda r:(r['priority'],r['id']))
