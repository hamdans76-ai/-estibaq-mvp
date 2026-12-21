"""Synthetic semantic retrieval adapter; encoder must be local and trusted."""
from math import isfinite, hypot
from quality_lab.core_knowledge import Document

def retrieve_semantic(documents, query, tenant, roles, encoder, limit=5):
    if not isinstance(tenant,str) or not tenant.strip() or not isinstance(roles,(set,frozenset)) or not roles or not isinstance(query,str) or not query.strip() or type(limit) is not int or not 1<=limit<=20:
        return []
    allowed=[d for d in documents if isinstance(d,Document) and d.synthetic is True and d.tenant==tenant and d.roles.intersection(roles)]
    if not allowed:
        return []
    vectors=list(encoder([query]+[d.text for d in allowed]))
    if len(vectors)!=len(allowed)+1:
        raise ValueError('encoder count mismatch')
    def unit(v):
        v=tuple(float(x) for x in v)
        if not v or not all(isfinite(x) for x in v):
            raise ValueError('invalid vector')
        norm=hypot(*v)
        if not norm or not isfinite(norm):
            raise ValueError('invalid norm')
        return tuple(x/norm for x in v)
    q=unit(vectors[0])
    hits=[]
    for d,v in zip(allowed,vectors[1:]):
        v=unit(v)
        if len(v)!=len(q):
            raise ValueError('dimension mismatch')
        score=sum(a*b for a,b in zip(q,v))
        if score>0:
            hits.append(dict(source=d.source,evidence=d.text,score=score))
    return sorted(hits,key=lambda h:(-h['score'],h['source'],h['evidence']))[:limit]
