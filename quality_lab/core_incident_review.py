"""Experimental incident evidence correlation; not deduplication or production auth.

Issue similarity and event identity are independent. Trusted adapters must
supply authenticated analyst scope and independently verified event references.
The lab never merges/deletes records or changes risk denominators.
"""
from dataclasses import dataclass
from itertools import combinations, islice
from math import hypot, isfinite
from collections import Counter, defaultdict
from quality_lab.core_intake import deduplicate
from quality_lab.core_duplicate_review import issue_hint, review_decision

MAX_INPUT_ROWS = 1000
MAX_ACCEPTED = 100

@dataclass(frozen=True)
class IncidentEvidence:
    # Synthetic fixture contract; real verification is outside this module.
    tenant: str
    source_type: str
    source_id: str
    authority_namespace: str
    event_token: str
    verified: bool
    synthetic: bool

def _key(row):
    return row["source_type"], row["source_id"]

def _reference(evidence, tenant, key):
    if evidence is None:
        return None
    if not isinstance(evidence, IncidentEvidence):
        raise ValueError("invalid incident evidence")
    if evidence.tenant != tenant or (evidence.source_type, evidence.source_id) != key:
        raise PermissionError("incident evidence scope mismatch")
    if evidence.synthetic is not True:
        raise ValueError("only synthetic incident evidence allowed")
    if evidence.verified is not True:
        return None
    if not all(isinstance(x, str) and x.strip() for x in
               (evidence.authority_namespace, evidence.event_token)):
        raise ValueError("verified incident evidence requires namespace and event token")
    return evidence.authority_namespace, evidence.event_token

def _relation(a, b):
    if a is None or b is None or a[0] != b[0]:
        return "unresolved"
    return "same_incident_review" if a[1] == b[1] else "distinct_incident_reference"

def _embed(texts, encoder):
    vectors = list(encoder(texts))
    if len(vectors) != len(texts):
        raise ValueError("encoder count mismatch")
    output = {}
    dims = None
    for text, vector in zip(texts, vectors):
        v = tuple(float(x) for x in vector)
        norm = hypot(*v)
        if not v or not norm or not isfinite(norm) or not all(isfinite(x) for x in v):
            raise ValueError("invalid vector")
        if dims is None:
            dims = len(v)
        elif len(v) != dims:
            raise ValueError("dimension mismatch")
        output[text] = tuple(x/norm for x in v)
    return output

def review_incidents(rows, tenant, roles, *, encoder=None, evidence_lookup=None):
    """Return scoped review suggestions only. No raw incident tokens or texts.

    evidence_lookup(tenant, source_key) is an independently trusted lab lookup.
    Raw complaint fields such as author_token or incident_token are NEVER used
    as proof of an event. References from different namespaces are incomparable.
    """
    if not isinstance(tenant, str) or not tenant.strip():
        raise ValueError("tenant required")
    if not isinstance(roles, (set, frozenset)) or "analyst" not in roles:
        raise PermissionError("analyst required")
    if encoder is not None and not callable(encoder):
        raise ValueError("invalid encoder")
    if evidence_lookup is not None and not callable(evidence_lookup):
        raise ValueError("invalid evidence lookup")
    batch = list(islice(rows, MAX_INPUT_ROWS+1))
    if len(batch) > MAX_INPUT_ROWS:
        raise ValueError("incident review input limit exceeded")
    intake = deduplicate(batch, tenant)
    selected = intake["rows"]
    if len(selected) > MAX_ACCEPTED:
        raise ValueError("incident review accepted limit exceeded")
    # Scope and exact-ID conflicts are filtered before any lookup or encoding.
    refs, hints, by_issue = {}, {}, defaultdict(list)
    for row in selected:
        key = _key(row)
        evidence = evidence_lookup(tenant, key) if evidence_lookup is not None else None
        refs[key] = _reference(evidence, tenant, key)
        hints[key] = issue_hint(row.get("text"))
        if hints[key] is not None:
            by_issue[hints[key]].append(row)
    relationship_counts = dict.fromkeys(
        ("same_incident_review", "distinct_incident_reference", "unresolved"), 0)
    incident_links = []
    for left, right in combinations(selected, 2):
        a, b = _key(left), _key(right)
        relation = _relation(refs[a], refs[b])
        relationship_counts[relation] += 1
        if relation == "same_incident_review":
            issue_relation = ("unknown" if hints[a] is None or hints[b] is None
                              else "same_hint" if hints[a] == hints[b] else "different_hint")
            incident_links.append(dict(left=a, right=b, decision=relation,
                                       reason="matching_scoped_verified_event_reference",
                                       issue_relation=issue_relation))
    eligible_groups = [group for group in by_issue.values() if len(group) > 1]
    texts = list(dict.fromkeys(row["text"] for group in eligible_groups for row in group))
    issue_links = []
    if encoder is not None and texts:
        embeddings = _embed(texts, encoder)
        for group in eligible_groups:
            for left, right in combinations(group, 2):
                a, b = _key(left), _key(right)
                score = max(-1.0, min(1.0, sum(x*y for x,y in
                            zip(embeddings[left["text"]], embeddings[right["text"]]))))
                decision = review_decision(left["text"], right["text"], score)
                if decision["decision"] == "review_candidate":
                    issue_links.append(dict(left=a, right=b, score=score, issue=hints[a],
                        decision="shared_issue_review", incident_relation=_relation(refs[a], refs[b])))
    issue_relation_counts = dict(Counter(link["incident_relation"] for link in issue_links))
    return dict(status="synthetic_review_only", auto_merge=False, accepted=len(selected),
                exact_duplicates=intake["duplicates"], conflicts=len(intake["conflicts"]),
                excluded=intake["excluded"], issue_counts=dict(sorted(Counter(
                    v for v in hints.values() if v is not None).items())),
                unknown_issue_count=sum(v is None for v in hints.values()),
                verified_reference_count=sum(v is not None for v in refs.values()),
                incident_pair_counts=relationship_counts, incident_links=incident_links,
                issue_links=issue_links, issue_link_incident_relations=issue_relation_counts,
                semantic_status="not_requested" if encoder is None else
                    "evaluated" if texts else "no_eligible_pairs")
