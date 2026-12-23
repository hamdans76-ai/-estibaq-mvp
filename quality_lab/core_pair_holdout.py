"""Offline synthetic-only semantic holdout review workflow.

Auth contexts and provenance assertions must come from a trustworthy external
steward; this module does not authenticate humans, prove rights, or prove
independence. No I/O, network, production data, or real complaint support.
Pin each digest externally before proceeding to the next step.
"""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from quality_lab.core_duplicate_review import RULES, REVIEW_FLOOR, canonical
from quality_lab.core_dialect_issue import decision_v2
from quality_lab.core_dialect_v3 import decision_v3
from quality_lab.core_similarity_eval import Pair, evaluate_pairs, DIAGNOSTIC_THRESHOLD

PARTITIONS = frozenset({"training", "development", "prior_evaluation"})
RELATIONS = frozenset({"same_issue", "different_issue", "uncertain"})
MODEL_REVISION = "694b61558aea4ae2512ed8d0e189d5cf8adc2259"
WEIGHTS_SHA256 = "993b2248881724788dcab8c644a91dfd63584b6e5604ff2037cb5541e1e38e7e"

def _digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")).encode("utf-8")).hexdigest()

def _token(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip() and len(value) <= 200

def _text(value):
    return isinstance(value, str) and 0 < len(value.strip()) <= 2000 and len(value) <= 2000 and bool(canonical(value))

@dataclass(frozen=True)
class Principal:
    tenant: str
    person_id: str
    roles: frozenset

def _require(actor, tenant, role):
    if (not isinstance(actor, Principal) or actor.tenant != tenant
            or not _token(actor.person_id) or not isinstance(actor.roles, frozenset)
            or role not in actor.roles):
        raise PermissionError("scope or role denied")

@dataclass(frozen=True)
class Exclusion:
    partition: str
    case_id: str
    group_id: str
    text: str

@dataclass(frozen=True)
class Case:
    tenant: str
    case_id: str
    left: str
    right: str
    left_group: str
    right_group: str
    source_ref: str
    author_id: str
    rights_confirmed: bool
    synthetic: bool = True
    source_kind: str = "independent_human_synthetic"
    split: str = "holdout"

@dataclass(frozen=True)
class Batch:
    tenant: str
    cases: tuple
    steward_id: str
    reviewer_ids: tuple
    adjudicator_id: str
    model_author_ids: tuple
    exclusions_sha256: str
    manifest_sha256: str

def _batch_contents(batch):
    value = asdict(batch)
    del value["manifest_sha256"]
    return value

def freeze(cases, exclusions, *, steward, reviewers, adjudicator, model_authors):
    """Reject any exact normalized text, case or source group overlap.

    Exclusion coverage is declared by the steward, not independently proven.
    Every required partition must have records; near duplicates need external
    review. Repeated groups within this pilot are rejected as well.
    """
    if not isinstance(steward, Principal) or not _token(steward.tenant):
        raise PermissionError("invalid steward")
    tenant = steward.tenant
    _require(steward, tenant, "data_steward")
    cases, exclusions = tuple(cases), tuple(exclusions)
    if isinstance(reviewers, str) or isinstance(model_authors, str):
        raise ValueError("reviewer and model author collections required")
    reviewers, model_authors = tuple(reviewers), tuple(model_authors)
    identities = (*reviewers, adjudicator, steward.person_id, *model_authors)
    if (len(reviewers) != 2 or not model_authors
            or not all(_token(x) for x in identities) or len(set(identities)) != len(identities)):
        raise ValueError("distinct reviewer, adjudicator, steward and model author identities required")
    if not exclusions or any(not isinstance(e, Exclusion) or e.partition not in PARTITIONS
                             or not _token(e.case_id) or not _token(e.group_id) or not _text(e.text)
                             for e in exclusions):
        raise ValueError("invalid exclusion manifest")
    if {e.partition for e in exclusions} != PARTITIONS:
        raise ValueError("training, development and prior evaluation exclusion coverage required")
    blocked_ids = {e.case_id for e in exclusions}
    blocked_groups = {e.group_id for e in exclusions}
    blocked_texts = {canonical(e.text) for e in exclusions}
    seen_ids, seen_groups, seen_texts = set(), set(), set()
    if not cases:
        raise ValueError("empty holdout")
    for case in cases:
        if not isinstance(case, Case) or case.tenant != tenant:
            raise PermissionError("case scope denied")
        if (case.synthetic is not True or case.rights_confirmed is not True
                or case.source_kind != "independent_human_synthetic" or case.split != "holdout"
                or not all(_token(v) for v in (case.case_id, case.left_group, case.right_group,
                                                case.source_ref, case.author_id))
                or not _text(case.left) or not _text(case.right)
                or case.author_id in identities):
            raise ValueError("ineligible source, authorship, rights or split")
        groups = {case.left_group, case.right_group}
        texts = {canonical(case.left), canonical(case.right)}
        if (case.case_id in blocked_ids | seen_ids or groups & (blocked_groups | seen_groups)
                or len(texts) != 2 or texts & (blocked_texts | seen_texts)):
            raise ValueError("holdout overlap or duplicate")
        seen_ids.add(case.case_id)
        seen_groups.update(groups)
        seen_texts.update(texts)
    exclusion_digest = _digest(sorted((asdict(e) for e in exclusions),
                                     key=lambda e: (e["partition"], e["case_id"], e["group_id"], e["text"])))
    fields = dict(tenant=tenant, cases=tuple(sorted(cases, key=lambda x: x.case_id)),
                  steward_id=steward.person_id, reviewer_ids=tuple(sorted(reviewers)),
                  adjudicator_id=adjudicator, model_author_ids=tuple(sorted(model_authors)),
                  exclusions_sha256=exclusion_digest)
    draft = Batch(**fields, manifest_sha256="")
    return Batch(**fields, manifest_sha256=_digest(_batch_contents(draft)))

def _check(batch, pinned):
    if (not isinstance(batch, Batch) or batch.manifest_sha256 != pinned
            or _digest(_batch_contents(batch)) != pinned):
        raise ValueError("holdout manifest checksum mismatch")

def blind_packet(batch, pinned, *, reviewer):
    _check(batch, pinned)
    _require(reviewer, batch.tenant, "model_reviewer")
    if reviewer.person_id not in batch.reviewer_ids:
        raise PermissionError("reviewer not assigned")
    # No source/author, model score, other reviewer or suggested label.
    return tuple({"case_id": c.case_id, "left": c.left, "right": c.right} for c in batch.cases)

@dataclass(frozen=True)
class Label:
    left_issue: str | None
    right_issue: str | None
    relation: str

def _label(label):
    if (not isinstance(label, Label) or label.relation not in RELATIONS
            or any(v is not None and (not isinstance(v, str) or v not in RULES)
                   for v in (label.left_issue, label.right_issue))):
        raise ValueError("invalid review label")
    a,b = label.left_issue,label.right_issue
    if (label.relation == "same_issue" and (a is None or a != b)
            or label.relation == "different_issue" and (a is None or b is None or a == b)):
        raise ValueError("inconsistent issue relation")

@dataclass(frozen=True)
class Review:
    manifest_sha256: str
    case_id: str
    reviewer_id: str
    label: Label

def record_review(batch, pinned, case_id, label, *, reviewer):
    _check(batch, pinned)
    _require(reviewer, batch.tenant, "model_reviewer")
    if reviewer.person_id not in batch.reviewer_ids:
        raise PermissionError("reviewer not assigned")
    if case_id not in {c.case_id for c in batch.cases}:
        raise ValueError("unknown case")
    _label(label)
    return Review(pinned, case_id, reviewer.person_id, label)

@dataclass(frozen=True)
class Gold:
    manifest_sha256: str
    reviews: tuple
    labels: tuple
    adjudicator_id: str
    agreement_count: int
    gold_sha256: str

def _gold_contents(gold):
    value = asdict(gold)
    del value["gold_sha256"]
    return value

def finalize(batch, pinned, reviews, resolutions, *, adjudicator):
    """Require two complete independent label submissions and exact resolution of disagreements."""
    _check(batch, pinned)
    _require(adjudicator, batch.tenant, "adjudicator")
    if adjudicator.person_id != batch.adjudicator_id:
        raise PermissionError("adjudicator not assigned")
    expected = {(c.case_id, r) for c in batch.cases for r in batch.reviewer_ids}
    submitted = {}
    for r in reviews:
        if (not isinstance(r, Review) or r.manifest_sha256 != pinned
                or (r.case_id,r.reviewer_id) not in expected or (r.case_id,r.reviewer_id) in submitted):
            raise ValueError("invalid, foreign or duplicate review")
        _label(r.label)
        submitted[r.case_id,r.reviewer_id] = r
    if set(submitted) != expected:
        raise ValueError("both blinded reviews required")
    disagreements = {c.case_id for c in batch.cases
                     if submitted[c.case_id,batch.reviewer_ids[0]].label != submitted[c.case_id,batch.reviewer_ids[1]].label}
    if not isinstance(resolutions, dict) or set(resolutions) != disagreements:
        raise ValueError("adjudication required for exactly the disagreements")
    for value in resolutions.values():
        _label(value)
    labels = tuple((c.case_id, resolutions[c.case_id] if c.case_id in disagreements
                    else submitted[c.case_id,batch.reviewer_ids[0]].label) for c in batch.cases)
    fields = dict(manifest_sha256=pinned, reviews=tuple(submitted[k] for k in sorted(submitted)),
                  labels=labels, adjudicator_id=adjudicator.person_id,
                  agreement_count=len(batch.cases)-len(disagreements))
    draft = Gold(**fields, gold_sha256="")
    return Gold(**fields, gold_sha256=_digest(_gold_contents(draft)))

def _aggregate(decisions):
    known = [(label, decision) for label, decision in decisions if label != "uncertain"]
    uncertain = [decision for label, decision in decisions if label == "uncertain"]
    tp = sum(label == "same_issue" and decision == "review_candidate" for label,decision in known)
    fp = sum(label == "different_issue" and decision == "review_candidate" for label,decision in known)
    tn = sum(label == "different_issue" and decision != "review_candidate" for label,decision in known)
    fn = sum(label == "same_issue" and decision != "review_candidate" for label,decision in known)
    return dict(tp=tp, fp=fp, tn=tn, fn=fn, precision=tp/(tp+fp) if tp+fp else 0.0,
                recall=tp/(tp+fn), f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.0,
                known_abstentions=sum(d=="abstain" for _,d in known),
                uncertain_count=len(uncertain), uncertain_flags=uncertain.count("review_candidate"),
                uncertain_abstentions=uncertain.count("abstain"))

def evaluate(batch, pinned, gold, pinned_gold, encoder, *, evaluator, model_revision, weights_sha256):
    """Aggregate only. Callback must be a separately verified local encoder.

    Model revision/hash here are caller attestations, not verification of
    executable code or weights. No inference until all scope/digest gates pass.
    """
    _check(batch,pinned)
    _require(evaluator,batch.tenant,"model_evaluator")
    # The evaluator may be a model author AFTER the labels are finalized,
    # but must not have acted as reviewer, steward, adjudicator or case author.
    if evaluator.person_id in (batch.steward_id,batch.adjudicator_id,*batch.reviewer_ids,
                               *(c.author_id for c in batch.cases)):
        raise PermissionError("evaluator independence required")
    if (not isinstance(gold,Gold) or gold.manifest_sha256 != pinned
            or gold.gold_sha256 != pinned_gold or _digest(_gold_contents(gold)) != pinned_gold
            or gold.adjudicator_id != batch.adjudicator_id):
        raise ValueError("gold checksum mismatch")
    if model_revision != MODEL_REVISION or weights_sha256 != WEIGHTS_SHA256:
        raise ValueError("unexpected model revision or weights attestation")
    labels = dict(gold.labels)
    if len(labels) != len(gold.labels) or set(labels) != {c.case_id for c in batch.cases}:
        raise ValueError("gold coverage mismatch")
    for label in labels.values():
        _label(label)
    counts = {r:sum(label.relation==r for label in labels.values()) for r in sorted(RELATIONS)}
    if not counts["same_issue"] or not counts["different_issue"]:
        raise ValueError("both definite classes required before inference")
    pairs = [Pair(c.case_id,c.left,c.right,labels[c.case_id].relation=="same_issue") for c in batch.cases]
    scores = evaluate_pairs(pairs,encoder)["cases"]
    variants = {}
    for name, decide in (("v2",decision_v2),("v3",decision_v3)):
        decisions = [(labels[p.case_id].relation,decide(p.left,p.right,score["score"])["decision"])
                     for p,score in zip(pairs,scores)]
        variants[name] = _aggregate(decisions)
    def lexical(left,right):
        a,b=set(canonical(left).split()),set(canonical(right).split())
        return len(a&b)/len(a|b) if a|b else 0.0
    data = [(labels[p.case_id].relation,lexical(p.left,p.right),score["score"])
            for p,score in zip(pairs,scores)]
    baselines = {}
    for name, scoring in (
        ("lexical",lambda l,d:l),
        ("dense",lambda l,d:d),
        ("hybrid",lambda l,d:.5*l+.5*max(0.0,d)),
    ):
        baselines[name] = _aggregate([
            (label,"review_candidate" if scoring(l,d)>=DIAGNOSTIC_THRESHOLD else "not_candidate")
            for label,l,d in data
        ])
    return dict(status="synthetic_only_review_metadata_not_independent_proof", n=len(pairs),
                label_counts=counts, source_count=len({c.source_ref for c in batch.cases}),
                exact_reviewer_agreement=gold.agreement_count/len(pairs),
                pilot_size_met=counts["same_issue"]>=100 and counts["different_issue"]+counts["uncertain"]>=100,
                floor=REVIEW_FLOOR, model_revision=model_revision, model_weights_attested=True,
                baseline_threshold=DIAGNOSTIC_THRESHOLD, hybrid_dense_weight=.5,
                baselines=baselines, no_auto_merge=True, no_auto_alert=True, **variants)
