"""Private, offline independent human urgency-review protocol (not accreditation).

Synthetic individual Saudi complaints only. No real customer data or contact,
network, credentials, model training, actual paid legacy inference or alerts.
Identity and rights attestations need independent human verification; digest
pins alone prove neither. Freeze both predictions and gold before scoring.
"""
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, replace
from math import sqrt
import re

from quality_lab.core_duplicate_review import canonical
from quality_lab.core_pair_holdout import Principal, Exclusion, PARTITIONS, _digest, _require, _text, _token
from quality_lab.core_pair_preflight import trigrams, MIN_PERCENT
from quality_lab.core_severity import assess_text

POLICY="independent-urgency-review-v1"
DOMAINS=frozenset({"government","retail","finance","digital"})
LABELS=frozenset({"urgent_review","routine_review","uncertain"})
MIN_COUNTS={"urgent_review":80,"routine_review":80,"uncertain":40}
MIN_PER_DOMAIN={"urgent_review":15,"routine_review":15,"uncertain":5}
TOTAL_TARGET=200
MAX_CASES=500
MAX_EXCLUSIONS=10000
LEGACY_MAIN="f04baefec3853bc1c00f9bada1516f1b23bdaca0"
SENTIMENTS=frozenset({"غاضب_جداً","سلبي","محايد","إيجابي"})
SHA=re.compile(r"[0-9a-f]{40}\Z")


@dataclass(frozen=True)
class UrgencyCase:
    tenant: str
    case_id: str
    group_id: str
    text: str
    domain: str
    source_ref: str
    author_id: str
    rights_confirmed: bool
    synthetic: bool=True
    source_kind: str="independent_human_synthetic"
    split: str="urgency_holdout"


@dataclass(frozen=True)
class UrgencyBatch:
    policy: str
    tenant: str
    cases: tuple
    steward_id: str
    reviewers: tuple
    adjudicator_id: str
    model_authors: tuple
    exclusions_sha256: str
    evidence_kind: str
    sha256: str


def _pin(value,pin,cls):
    if type(value) is not cls:
        raise ValueError("invalid pinned artifact")
    fields=asdict(value)
    stored=fields.pop("sha256")
    if pin!=stored or _digest(fields)!=pin:
        raise ValueError("pinned artifact checksum mismatch")


def _sealed(value):
    fields=asdict(value)
    fields.pop("sha256")
    return replace(value,sha256=_digest(fields))


def freeze_cases(cases,exclusions,*,steward,reviewers,adjudicator,model_authors,evidence_kind):
    """Reuse semantic review identity/exclusion principles, but separate cases.

    Required exclusion sets include prior semantic-pair texts and all prior
    urgency evaluations. Lexical screening is not a proof of independence.
    """
    if not isinstance(steward, Principal) or not _token(steward.tenant):
        raise PermissionError("invalid steward")
    _require(steward,steward.tenant,"data_steward")
    if (type(cases) is not tuple or not 1<=len(cases)<=MAX_CASES
            or type(exclusions) is not tuple or not 1<=len(exclusions)<=MAX_EXCLUSIONS
            or type(reviewers) is not tuple or len(reviewers)!=2
            or type(model_authors) is not tuple or not model_authors
            or evidence_kind not in ("fixture_only","human_submission_unverified")):
        raise ValueError("invalid urgency sample configuration")
    identities=(steward.person_id,*reviewers,adjudicator,*model_authors)
    if not all(_token(i) for i in identities) or len(set(identities))!=len(identities):
        raise ValueError("distinct steward/reviewer/adjudicator/model author ids required")
    if any(type(e) is not Exclusion or e.partition not in PARTITIONS or
           not _token(e.case_id) or not _token(e.group_id) or not _text(e.text)
           for e in exclusions) or {e.partition for e in exclusions}!=PARTITIONS:
        raise ValueError("complete declared exclusion partitions required")
    seen_ids={e.case_id for e in exclusions}
    seen_groups={e.group_id for e in exclusions}
    seen_texts={canonical(e.text) for e in exclusions}
    postings=defaultdict(list)
    lengths=[]
    def add(grams):
        i=len(lengths)
        lengths.append(len(grams))
        for g in grams:
            postings[g].append(i)
    for e in exclusions:
        add(trigrams(e.text))
    for c in cases:
        if type(c) is not UrgencyCase or c.tenant!=steward.tenant:
            raise PermissionError("case outside authorized tenant")
        if (c.synthetic is not True or c.rights_confirmed is not True
                or c.source_kind!="independent_human_synthetic" or c.split!="urgency_holdout"
                or c.domain not in DOMAINS or not _text(c.text)
                or not all(_token(x) for x in (c.case_id,c.group_id,c.source_ref,c.author_id))
                or c.author_id in identities):
            raise ValueError("ineligible urgency case")
        normalized=canonical(c.text)
        grams=trigrams(c.text)
        if not grams or c.case_id in seen_ids or c.group_id in seen_groups or normalized in seen_texts:
            raise ValueError("duplicate or exclusion overlap")
        overlap=Counter(i for g in grams for i in postings[g])
        if any(n*100>=MIN_PERCENT*(len(grams)+lengths[i]-n) for i,n in overlap.items()):
            raise ValueError("possible lexical overlap")
        seen_ids.add(c.case_id)
        seen_groups.add(c.group_id)
        seen_texts.add(normalized)
        add(grams)
    ex_digest=_digest(sorted((asdict(e) for e in exclusions),
                          key=lambda e:(e["partition"],e["case_id"],e["group_id"],e["text"])))
    return _sealed(UrgencyBatch(POLICY,steward.tenant,tuple(sorted(cases,key=lambda c:c.case_id)),
                   steward.person_id,tuple(sorted(reviewers)),adjudicator,tuple(sorted(model_authors)),
                   ex_digest,evidence_kind,""))


def blind_packet(batch,pin,*,reviewer):
    _pin(batch,pin,UrgencyBatch)
    _require(reviewer,batch.tenant,"model_reviewer")
    if reviewer.person_id not in batch.reviewers:
        raise PermissionError("reviewer not assigned")
    # No domain quota, source, author, model outputs or other review.
    return tuple(dict(case_id=c.case_id,text=c.text) for c in batch.cases)


@dataclass(frozen=True)
class UrgencyReview:
    manifest_sha256: str
    case_id: str
    reviewer_id: str
    label: str


def record_review(batch,pin,case_id,label,*,reviewer):
    blind_packet(batch,pin,reviewer=reviewer)
    if case_id not in {c.case_id for c in batch.cases} or label not in LABELS:
        raise ValueError("invalid label/case")
    return UrgencyReview(pin,case_id,reviewer.person_id,label)


@dataclass(frozen=True)
class UrgencyGold:
    manifest_sha256: str
    reviews: tuple
    labels: tuple
    adjudicator_id: str
    agreement_count: int
    sha256: str


def finalize(batch,pin,reviews,resolutions,*,adjudicator):
    _pin(batch,pin,UrgencyBatch)
    _require(adjudicator,batch.tenant,"adjudicator")
    if adjudicator.person_id!=batch.adjudicator_id:
        raise PermissionError("adjudicator not assigned")
    expected={(c.case_id,r) for c in batch.cases for r in batch.reviewers}
    seen={}
    for r in reviews:
        if (type(r) is not UrgencyReview or r.manifest_sha256!=pin or r.label not in LABELS
                or (r.case_id,r.reviewer_id) not in expected or (r.case_id,r.reviewer_id) in seen):
            raise ValueError("invalid or duplicate human submission")
        seen[r.case_id,r.reviewer_id]=r
    if set(seen)!=expected:
        raise ValueError("two complete blind submissions required")
    disagreements={c.case_id for c in batch.cases
                   if seen[c.case_id,batch.reviewers[0]].label!=seen[c.case_id,batch.reviewers[1]].label}
    if type(resolutions) is not dict or set(resolutions)!=disagreements or any(v not in LABELS for v in resolutions.values()):
        raise ValueError("adjudication required for exactly all disagreements")
    labels=tuple((c.case_id,resolutions[c.case_id] if c.case_id in disagreements
                 else seen[c.case_id,batch.reviewers[0]].label) for c in batch.cases)
    return _sealed(UrgencyGold(pin,tuple(seen[k] for k in sorted(seen)),labels,
                  adjudicator.person_id,len(batch.cases)-len(disagreements),""))


@dataclass(frozen=True)
class LegacyInput:
    case_id: str
    sentiment: str | None
    urgency_score: int | None


@dataclass(frozen=True)
class UrgencyPredictions:
    manifest_sha256: str
    candidate_sha: str
    legacy_sha: str
    capture_ref: str
    origin: str
    legacy_inputs: tuple
    decisions: tuple
    sha256: str


def _legacy_flag(value):
    if value.sentiment is None and value.urgency_score is None:
        return None
    if (value.sentiment not in SENTIMENTS or type(value.urgency_score) is not int
            or not 1<=value.urgency_score<=10):
        raise ValueError("invalid normalized legacy result")
    return value.sentiment=="غاضب_جداً" or value.urgency_score>=8


def freeze_predictions(batch,pin,legacy_inputs,*,steward,candidate_sha,capture_ref,origin):
    """Capture text cue exactly as gradual integration does, before gold reveal.

    Legacy inputs are externally supplied normalized outputs, or explicit
    fixture values. This function never calls GPT or certifies their origin.
    """
    _pin(batch,pin,UrgencyBatch)
    _require(steward,batch.tenant,"data_steward")
    if (steward.person_id!=batch.steward_id or not isinstance(candidate_sha,str)
            or SHA.fullmatch(candidate_sha) is None or not _token(capture_ref)
            or origin not in ("fixture_only","external_capture_unverified")):
        raise ValueError("invalid capture configuration")
    if batch.evidence_kind=="fixture_only" and origin!="fixture_only":
        raise ValueError("fixture must remain fixture")
    expected={c.case_id for c in batch.cases}
    indexed={}
    for value in legacy_inputs:
        if type(value) is not LegacyInput or value.case_id not in expected or value.case_id in indexed:
            raise ValueError("invalid legacy input association")
        _legacy_flag(value)
        indexed[value.case_id]=value
    if set(indexed)!=expected:
        raise ValueError("explicit missing legacy outputs required")
    decisions=[]
    for case in batch.cases:
        old=_legacy_flag(indexed[case.case_id])
        new=assess_text(case.text)["priority"]=="urgent_review"
        combined=True if old is True or new else None if old is None else False
        decisions.append((case.case_id,old,new,combined))
    return _sealed(UrgencyPredictions(pin,candidate_sha,LEGACY_MAIN,capture_ref,origin,
                   tuple(indexed[k] for k in sorted(indexed)),tuple(decisions),""))


def wilson_lower(k,n):
    if n==0:
        return None
    z=1.959963984540054
    p=k/n
    return (p+z*z/(2*n)-z*sqrt((p*(1-p)+z*z/(4*n))/n))/(1+z*z/n)


def _metrics(data):
    urgent=[v for label,v in data if label=="urgent_review"]
    routine=[v for label,v in data if label=="routine_review"]
    uncertain=[v for label,v in data if label=="uncertain"]
    tp=sum(v is True for v in urgent)
    missed=sum(v is not True for v in urgent)
    fp=sum(v is True for v in routine)
    tn=sum(v is False for v in routine)
    return dict(urgent=len(urgent),routine=len(routine),uncertain=len(uncertain),tp=tp,
                urgent_missed=missed,urgent_abstained=sum(v is None for v in urgent),
                fp=fp,tn=tn,routine_abstained=sum(v is None for v in routine),
                precision=tp/(tp+fp) if tp+fp else None,
                recall=tp/len(urgent) if urgent else None,
                recall_wilson_lower95=wilson_lower(tp,len(urgent)),
                routine_flag_rate=fp/len(routine) if routine else None,
                definite_coverage=sum(v is not None for v in urgent+routine)/len(urgent+routine)
                    if urgent or routine else None,
                uncertain_flags=sum(v is True for v in uncertain),
                uncertain_abstained=sum(v is None for v in uncertain),
                uncertain_unflagged=sum(v is False for v in uncertain))


def evaluate(batch,pin,gold,gold_pin,predictions,prediction_pin,*,candidate_sha,steward):
    _pin(batch,pin,UrgencyBatch)
    _pin(gold,gold_pin,UrgencyGold)
    _pin(predictions,prediction_pin,UrgencyPredictions)
    _require(steward,batch.tenant,"data_steward")
    if (steward.person_id!=batch.steward_id or gold.manifest_sha256!=pin
            or predictions.manifest_sha256!=pin or predictions.candidate_sha!=candidate_sha
            or predictions.legacy_sha!=LEGACY_MAIN or gold.adjudicator_id!=batch.adjudicator_id):
        raise ValueError("case/candidate or steward binding mismatch")
    labels=dict(gold.labels)
    decisions={d[0]:d[1:] for d in predictions.decisions}
    ids={c.case_id for c in batch.cases}
    if set(labels)!=ids or set(decisions)!=ids or len(gold.labels)!=len(ids) or len(predictions.decisions)!=len(ids):
        raise ValueError("incomplete evaluation artifacts")
    # Ensure pins are for the complete canonical workflow, not only compatible ids.
    expected={(c.case_id,r) for c in batch.cases for r in batch.reviewers}
    if ({(r.case_id,r.reviewer_id) for r in gold.reviews}!=expected or len(gold.reviews)!=len(expected)
            or any(r.manifest_sha256!=pin or r.label not in LABELS for r in gold.reviews)
            or any(label not in LABELS for label in labels.values())):
        raise ValueError("invalid gold review manifest")
    review_index={(r.case_id,r.reviewer_id):r.label for r in gold.reviews}
    agreed={cid:review_index[cid,batch.reviewers[0]] for cid in ids
            if review_index[cid,batch.reviewers[0]]==review_index[cid,batch.reviewers[1]]}
    if gold.agreement_count!=len(agreed) or any(labels[cid]!=label for cid,label in agreed.items()):
        raise ValueError("agreed labels or agreement count changed")
    if predictions.origin not in ("fixture_only","external_capture_unverified") or (
            batch.evidence_kind=="fixture_only" and predictions.origin!="fixture_only"):
        raise ValueError("invalid capture origin")
    inputs={v.case_id:v for v in predictions.legacy_inputs}
    if set(inputs)!=ids or len(predictions.legacy_inputs)!=len(ids):
        raise ValueError("invalid legacy capture coverage")
    for cid,(old,new,combined) in decisions.items():
        if (old is not _legacy_flag(inputs[cid]) or type(new) is not bool
                or combined is not (True if old is True or new else None if old is None else False)):
            raise ValueError("inconsistent captured warning")
    counts=Counter(labels.values())
    strata={domain:Counter(labels[c.case_id] for c in batch.cases if c.domain==domain) for domain in sorted(DOMAINS)}
    composition=(len(ids)>=TOTAL_TARGET and all(counts[k]>=n for k,n in MIN_COUNTS.items())
                 and all(all(s[k]>=v for k,v in MIN_PER_DOMAIN.items()) for s in strata.values()))
    arms={}
    for i,name in enumerate(("legacy","text","parallel")):
        arms[name]=_metrics([(labels[c.case_id],decisions[c.case_id][i]) for c in batch.cases])
    parallel=arms["parallel"]
    legacy_missing=sum(d[0] is None for d in decisions.values())
    suppressed=sum(d[0] is True and d[2] is not True for d in decisions.values())
    floor=(composition and legacy_missing==0 and suppressed==0
           and parallel["recall"] is not None and parallel["recall"]>=.95
           and parallel["recall_wilson_lower95"]>=.90 and parallel["routine_flag_rate"]<=.20)
    fixture=batch.evidence_kind=="fixture_only" or predictions.origin=="fixture_only"
    status=("fixture_only_not_independent" if fixture else
            "diagnostic_floor_met_external_verification_required" if floor else "diagnostic_floor_not_met")
    return dict(policy=POLICY,status=status,cases=len(ids),gold_labels=dict(counts),
                label_counts_by_domain={k:dict(v) for k,v in strata.items()},
                reviewer_exact_agreement=gold.agreement_count/len(ids),composition_met=composition,
                legacy_missing=legacy_missing,legacy_warnings_suppressed=suppressed,
                arms=arms,diagnostic_floor_met=floor if not fixture else False,
                independent_identity_verified=False,production_switch_authorized=False,
                semantic_pair_credit=0)
