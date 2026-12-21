"""Synthetic training preparation, never an independent holdout."""
from collections import defaultdict
from quality_lab.hybrid import normalize
from quality_lab.core_eval_protocol import LABELS

def prepare(records, tenant, holdout=()):
    blocked_text={normalize(r['text']).strip() for r in holdout}
    blocked_groups={r['group_id'] for r in holdout}
    blocked_ids={r['id'] for r in holdout}
    groups=defaultdict(list)
    excluded=0
    for r in records:
        if (r.get('tenant')!=tenant or r.get('is_test') is not True
            or r.get('reviewed') is not True or r.get('rights_confirmed') is not True
            or r.get('split')!='training_only' or r.get('sentiment') not in LABELS
            or not all(isinstance(r.get(k),str) and r[k].strip() for k in ('id','text','group_id','provenance','reviewer_id'))):
            excluded+=1
            continue
        key=normalize(r['text']).strip()
        if key in blocked_text or r['group_id'] in blocked_groups or r['id'] in blocked_ids:
            excluded+=1
            continue
        groups[key].append(r)
    rows=[]
    conflicts=duplicates=0
    ids=defaultdict(set)
    for key,items in groups.items():
        for r in items:
            ids[r['id']].add(key)
    for key,items in sorted(groups.items()):
        if len({(r['sentiment'],r['group_id']) for r in items})!=1 or any(len(ids[r['id']])>1 for r in items):
            conflicts+=len(items)
            continue
        rows.append(dict(min(items,key=lambda r:(r['id'],r['reviewer_id']))))
        duplicates+=len(items)-1
    return dict(rows=rows,excluded=excluded,conflicts=conflicts,duplicates=duplicates)
