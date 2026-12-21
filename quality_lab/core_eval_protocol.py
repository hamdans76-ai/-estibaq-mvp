"""Evaluation protocol: metadata checks, not proof of independent human review."""
from quality_lab.hybrid import normalize

LABELS = {'positive','negative','neutral'}

def validate_holdout(train, holdout):
    if not holdout:
        raise ValueError('empty holdout')
    texts = {normalize(r['text']).strip() for r in train}
    groups = {r.get('group_id') for r in train if r.get('group_id')}
    ids, seen, counts = set(), set(), dict.fromkeys(sorted(LABELS),0)
    for r in holdout:
        if not all(isinstance(r.get(k),str) and r[k].strip()
                   for k in ('id','text','group_id','provenance','reviewer_id')):
            raise ValueError('missing provenance or review metadata')
        if r.get('reviewed') is not True or r.get('rights_confirmed') is not True:
            raise ValueError('unreviewed or rights unknown')
        t = normalize(r['text']).strip()
        if r['id'] in ids or t in texts or t in seen or r['group_id'] in groups:
            raise ValueError('overlap or duplicate')
        if r.get('sentiment') not in LABELS:
            raise ValueError('invalid label')
        ids.add(r['id'])
        seen.add(t)
        counts[r['sentiment']] += 1
    if not all(counts.values()):
        raise ValueError('missing class')
    return counts
