"""Experimental reciprocal rank fusion; synthetic documents only."""
from quality_lab.core_knowledge import retrieve
from quality_lab.core_semantic import retrieve_semantic

def search(documents,query,tenant,roles,encoder,limit=5):
    if not isinstance(roles,(set,frozenset)) or not roles or not isinstance(query,str) or not query.strip() or type(limit) is not int or not 1<=limit<=20:
        return []
    docs=list(documents)
    ranked=(retrieve(docs,query,tenant,roles,20),retrieve_semantic(docs,query,tenant,roles,encoder,20))
    scores={}
    for hits in ranked:
        seen=set()
        for rank,hit in enumerate(hits,1):
            key=(hit['source'],hit['evidence'])
            if key not in seen:
                scores[key]=scores.get(key,0)+1/(60+rank)
                seen.add(key)
    return [dict(source=k[0],evidence=k[1],score=v) for k,v in sorted(scores.items(),key=lambda item:(-item[1],item[0]))[:limit]]
