"""Isolated retrieval evaluation. Synthetic evidence and scoped callers only.

Report ranking metrics; never interpret a diagnostic sample as model acceptance.
"""
from math import isfinite
from time import perf_counter
from quality_lab.core_knowledge import Document, retrieve
from quality_lab.core_semantic import retrieve_semantic
from quality_lab.core_hybrid_retrieval import search

def evaluate(documents, cases, tenant, roles, encoder, k=3):
    if not isinstance(tenant, str) or not tenant.strip():
        raise ValueError("tenant required")
    if not isinstance(roles, (set, frozenset)) or not roles:
        raise ValueError("roles required")
    if type(k) is not int or not 1 <= k <= 20:
        raise ValueError("invalid k")
    cases = list(cases)
    if not cases:
        raise ValueError("empty evaluation")
    unique = set()
    for query, expected in cases:
        if not isinstance(query, str) or not query.strip() or not isinstance(expected, str) or not expected.strip():
            raise ValueError("invalid case")
        if query in unique:
            raise ValueError("duplicate query")
        unique.add(query)
    documents = list(documents)
    allowed = {(d.source, d.text) for d in documents
               if isinstance(d, Document) and d.synthetic is True
               and d.tenant == tenant and d.roles.intersection(roles)}
    methods = {
        "lexical": lambda q: retrieve(documents, q, tenant, roles, k),
        "dense": lambda q: retrieve_semantic(documents, q, tenant, roles, encoder, k),
        "hybrid": lambda q: search(documents, q, tenant, roles, encoder, k),
    }
    metrics = {}
    for name, method in methods.items():
        ranks = []
        start = perf_counter()
        for query, expected in cases:
            hits = method(query)
            if any(not isinstance(hit, dict) or not isinstance(hit.get("source"), str) for hit in hits):
                raise ValueError("invalid retrieval hit")
            if any((hit['source'], hit.get('evidence')) not in allowed for hit in hits):
                raise PermissionError('retrieval returned evidence outside authorized scope')
            rank = next((i for i, hit in enumerate(hits, 1) if hit["source"] == expected), 0)
            ranks.append(rank)
        n = len(ranks)
        stats = {
            "n": n,
            "elapsed_seconds": perf_counter() - start,
            "recall_at_1": sum(rank == 1 for rank in ranks) / n,
            "recall_at_k": sum(rank > 0 for rank in ranks) / n,
            "mrr_at_k": sum(1 / rank if rank else 0 for rank in ranks) / n,
            "ranks": ranks,
            "status": "synthetic_diagnostic",
        }
        if not all(isfinite(value) for value in (stats["recall_at_1"], stats["recall_at_k"], stats["mrr_at_k"])):
            raise ValueError("invalid metric")
        metrics[name] = stats
    return metrics
