"""Private, offline eight-field legacy contract comparison, not model acceptance.

Use a frozen urgency holdout with explicit synthetic source/location contexts.
No inference, live replay, send, persistence of raw outputs or actual IAM.
Hash equality is literal equality, not a semantic quality measure or proof of
provenance. Private artifacts/pins must be authenticated independently.
"""
from dataclasses import dataclass
import re

from quality_lab.core_gradual_integration import SENTIMENTS, DEPARTMENTS
from quality_lab.core_pair_holdout import _digest, _require, _token
from quality_lab.core_urgency_protocol import UrgencyBatch, LEGACY_MAIN, SHA, _sealed, _pin

POLICY="individual-contract-parity-v1"
FIELDS=("sanitized_text","sentiment","urgency_score","root_cause","department",
        "early_warning","executive_action","pr_draft")
HEX=re.compile(r"[0-9a-f]{64}\Z")
ORIGINS=frozenset({"fixture_only","external_capture_unverified"})


@dataclass(frozen=True)
class Context:
    case_id: str
    source: str
    location: str


@dataclass(frozen=True)
class ContractManifest:
    policy: str
    urgency_manifest_sha256: str
    tenant: str
    steward_id: str
    candidate_sha: str
    legacy_sha: str
    evidence_kind: str
    # Each row is (case_id, source, location, exact input checksum).
    inputs: tuple
    sha256: str


def _actor(manifest,steward):
    _require(steward,manifest.tenant,"data_steward")
    if steward.person_id!=manifest.steward_id:
        raise PermissionError("steward not assigned")


def freeze_manifest(batch,batch_pin,contexts,*,steward,candidate_sha):
    _pin(batch,batch_pin,UrgencyBatch)
    _actor(batch,steward)
    if (type(contexts) is not tuple or not isinstance(candidate_sha,str)
            or SHA.fullmatch(candidate_sha) is None or candidate_sha==LEGACY_MAIN
            or batch.evidence_kind not in ("fixture_only","human_submission_unverified")):
        raise ValueError("invalid contract manifest")
    cases={c.case_id:c for c in batch.cases}
    index={}
    for ctx in contexts:
        if (type(ctx) is not Context or ctx.case_id not in cases or ctx.case_id in index
                or not _token(ctx.source) or not _token(ctx.location)):
            raise ValueError("invalid or duplicate source/location context")
        index[ctx.case_id]=ctx
    if set(index)!=set(cases):
        raise ValueError("context required for every held-out record")
    inputs=tuple((cid,index[cid].source,index[cid].location,_digest(
                    {"batch":batch_pin,"case_id":cid,"text":cases[cid].text,
                     "source":index[cid].source,"location":index[cid].location}))
                 for cid in sorted(cases))
    return _sealed(ContractManifest(POLICY,batch_pin,batch.tenant,batch.steward_id,
                                    candidate_sha,LEGACY_MAIN,batch.evidence_kind,inputs,""))


def private_inputs(batch,batch_pin,manifest,pin,*,steward):
    _pin(batch,batch_pin,UrgencyBatch)
    _pin(manifest,pin,ContractManifest)
    _actor(manifest,steward)
    if manifest.urgency_manifest_sha256!=batch_pin or manifest.tenant!=batch.tenant:
        raise ValueError("holdout context mismatch")
    cases={c.case_id:c for c in batch.cases}
    return tuple(dict(case_id=cid,text=cases[cid].text,source=source,location=location,
                      input_sha256=sha) for cid,source,location,sha in manifest.inputs)


def _valid_text(value):
    return type(value) is str and bool(value.strip()) and len(value)<=8000


def _invalid_fields(output):
    # Restrict to the normalized contract supported in this lab. Main may
    # produce non-string PR drafts or empty notes; count them as unsupported,
    # not silently normalize them or claim compatibility.
    if type(output) is not dict:
        return ("output_shape",)
    invalid=set(FIELDS)-set(output)
    if set(output)-set(FIELDS):
        invalid.add("unexpected_fields")
    for field in ("sanitized_text","root_cause","executive_action"):
        if not _valid_text(output.get(field)):
            invalid.add(field)
    sentiment=output.get("sentiment")
    score=output.get("urgency_score")
    department=output.get("department")
    if type(sentiment) is not str or sentiment not in SENTIMENTS:
        invalid.add("sentiment")
    if type(score) is not int or not 1<=score<=10:
        invalid.add("urgency_score")
    if type(department) is not str or department not in DEPARTMENTS:
        invalid.add("department")
    pr=output.get("pr_draft")
    if pr is not None and not _valid_text(pr):
        invalid.add("pr_draft")
    if (type(output.get("early_warning")) is not bool or
            ("sentiment" not in invalid and "urgency_score" not in invalid
             and output["early_warning"]!=(score>=8 or sentiment=="غاضب_جداً"))):
        invalid.add("early_warning")
    return tuple(sorted(invalid))


@dataclass(frozen=True)
class Result:
    case_id: str
    input_sha256: str
    output: dict | None


@dataclass(frozen=True)
class Captured:
    case_id: str
    input_sha256: str
    state: str
    raw_sha256: str
    field_sha256: tuple
    invalid_fields: tuple
    warning: bool | None


@dataclass(frozen=True)
class ContractCapture:
    manifest_sha256: str
    arm: str
    engine_sha: str
    capture_ref: str
    origin: str
    results: tuple
    sha256: str


def freeze_capture(manifest,pin,arm,results,*,steward,engine_sha,capture_ref,origin):
    _pin(manifest,pin,ContractManifest)
    _actor(manifest,steward)
    versions={"legacy":manifest.legacy_sha,"candidate":manifest.candidate_sha}
    if (arm not in versions or engine_sha!=versions[arm] or not _token(capture_ref)
            or origin not in ORIGINS or type(results) is not tuple
            or (manifest.evidence_kind=="fixture_only" and origin!="fixture_only")):
        raise ValueError("invalid capture configuration")
    expected={row[0]:row[3] for row in manifest.inputs}
    actual={}
    for row in results:
        if (type(row) is not Result or row.case_id not in expected or row.case_id in actual
                or row.input_sha256!=expected[row.case_id]):
            raise ValueError("output not uniquely bound to input")
        # Private digest includes the complete captured JSON even on shape
        # failure; never include arbitrary output field names in aggregates.
        raw_hash=_digest(row.output)
        errors=() if row.output is None else _invalid_fields(row.output)
        state="missing" if row.output is None else "invalid" if errors else "valid"
        field_hashes=tuple((k,_digest(row.output[k])) for k in FIELDS) if state=="valid" else ()
        warning=row.output["early_warning"] if state=="valid" else None
        actual[row.case_id]=Captured(row.case_id,row.input_sha256,state,raw_hash,field_hashes,errors,warning)
    if set(actual)!=set(expected):
        raise ValueError("explicit missing record required for every input")
    return _sealed(ContractCapture(pin,arm,engine_sha,capture_ref,origin,
                                   tuple(actual[c] for c in sorted(actual)),""))


def _index(manifest,pin,capture,cap_pin,arm):
    _pin(capture,cap_pin,ContractCapture)
    version=manifest.legacy_sha if arm=="legacy" else manifest.candidate_sha
    if (capture.manifest_sha256!=pin or capture.arm!=arm or capture.engine_sha!=version
            or capture.origin not in ORIGINS or not _token(capture.capture_ref)
            or (manifest.evidence_kind=="fixture_only" and capture.origin!="fixture_only")):
        raise ValueError("capture/version mismatch")
    expected={r[0]:r[3] for r in manifest.inputs}
    index={}
    for row in capture.results:
        if (type(row) is not Captured or row.case_id not in expected or row.case_id in index
                or row.input_sha256!=expected[row.case_id] or not HEX.fullmatch(row.raw_sha256)
                or row.state not in ("valid","missing","invalid")):
            raise ValueError("invalid captured record")
        if row.state=="valid":
            if (tuple(k for k,v in row.field_sha256)!=FIELDS or
                    any(not HEX.fullmatch(v) for k,v in row.field_sha256)
                    or type(row.warning) is not bool or row.invalid_fields
                    or dict(row.field_sha256)["early_warning"]!=_digest(row.warning)):
                raise ValueError("invalid field or warning binding")
        elif (row.field_sha256 or row.warning is not None or
              (row.state=="missing" and (row.invalid_fields or row.raw_sha256!=_digest(None))) or
              (row.state=="invalid" and (not row.invalid_fields or
               set(row.invalid_fields)-(set(FIELDS)|{"output_shape","unexpected_fields"})))):
            raise ValueError("invalid missing/unsupported record")
        index[row.case_id]=row
    if set(index)!=set(expected):
        raise ValueError("capture coverage mismatch")
    return index


def compare(manifest,pin,legacy,legacy_pin,candidate,candidate_pin,*,steward):
    _pin(manifest,pin,ContractManifest)
    _actor(manifest,steward)
    old=_index(manifest,pin,legacy,legacy_pin,"legacy")
    new=_index(manifest,pin,candidate,candidate_pin,"candidate")
    if legacy.capture_ref==candidate.capture_ref:
        raise ValueError("distinct capture references required")
    status={arm:{s:sum(r.state==s for r in records.values()) for s in ("valid","missing","invalid")}
            for arm,records in (("legacy",old),("candidate",new))}
    invalid={arm:{k:sum(k in r.invalid_fields for r in records.values())
                  for k in (*FIELDS,"output_shape","unexpected_fields")}
             for arm,records in (("legacy",old),("candidate",new))}
    comparable=[cid for cid in old if old[cid].state==new[cid].state=="valid"]
    equal={k:sum(dict(old[c].field_sha256)[k]==dict(new[c].field_sha256)[k]
                 for c in comparable) for k in FIELDS}
    known=sum(r.warning is True for r in old.values())
    retained=sum(old[c].warning is True and new[c].warning is True for c in old)
    suppressed=sum(old[c].warning is True and new[c].warning is False for c in old)
    unknown=sum(old[c].warning is True and new[c].warning is None for c in old)
    added=sum(old[c].warning is False and new[c].warning is True for c in old)
    fixture=manifest.evidence_kind=="fixture_only" or any(c.origin=="fixture_only" for c in (legacy,candidate))
    structural_complete=len(comparable)==len(old) and suppressed==0 and unknown==0
    return dict(policy=POLICY,cases=len(old),state_counts=status,invalid_field_counts=invalid,
                comparable=len(comparable),literal_equal_counts=equal,
                literal_different_counts={k:len(comparable)-v for k,v in equal.items()},
                legacy_warnings=known,retained_warnings=retained,suppressed_warnings=suppressed,
                candidate_unknown_for_legacy_warning=unknown,added_warnings=added,
                candidate_warnings_with_legacy_unknown=sum(old[c].warning is None and new[c].warning is True for c in old),
                status="fixture_only" if fixture else "structural_complete_human_review_required"
                    if structural_complete else "structural_gap_detected",
                structurally_complete=structural_complete,independent_provenance_verified=False,
                free_text_quality_verified=False,safe_rollback_verified=False,
                production_switch_authorized=False,semantic_pair_credit=0)
