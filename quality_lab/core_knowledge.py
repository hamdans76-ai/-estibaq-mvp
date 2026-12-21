"""Synthetic-only lexical retrieval baseline. Not production authentication or RAG."""
from dataclasses import dataclass
import re
from quality_lab.hybrid import normalize

@dataclass(frozen=True)
class Document:
    tenant: str
    source: str
    text: str
    roles: frozenset
    synthetic: bool = True

def tokens(text):
    return set(re.findall(r"\w+", normalize(text).lower()))

def retrieve(documents, query, tenant, roles, limit=5):
    if not tenant or not roles or type(limit) is not int or not 1 <= limit <= 20:
        return []
    q = tokens(query)
    hits = []
    for doc in documents:
        if doc.synthetic is not True or doc.tenant != tenant or not doc.roles.intersection(roles):
            continue
        score = len(q & tokens(doc.text))
        if score:
            hits.append((score, doc.source, doc.text))
    return [{"source": source, "evidence": evidence, "score": score}
            for score, source, evidence in sorted(hits, key=lambda h: (-h[0], h[1], h[2]))[:limit]]
