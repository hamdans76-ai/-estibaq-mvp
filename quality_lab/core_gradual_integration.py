"""Phase 1 opt-in parallel review on one authorized synthetic snapshot.

Preserve the *normalized* main per-feedback warning contract from a trusted
synthetic fixture (not a GPT-4o-mini invocation). Keep individual unverified
text cues and 24-hour group review separate. No database writes, paid APIs,
notifications, live switch, model approval or production application import.
"""
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import hashlib
import hmac
import json

from quality_lab.core_engine_review import compare_result
from quality_lab.core_intake import deduplicate
from quality_lab.core_scoped_pipeline import (
    MAX_ROWS, ScopedBatch, _validate_batch, scoped_run,
)
from quality_lab.core_severity import assess_text
from quality_lab.service_quality import Scope

SENTIMENTS=frozenset({"غاضب_جداً","سلبي","محايد","إيجابي"})
DEPARTMENTS=frozenset({"تقنية المعلومات","خدمة المستفيدين","العمليات الميدانية","الإدارة المالية"})
SIGNALS=frozenset({"safety","financial","service_blocked"})
POLICY="synthetic-parallel-integration-v1"


@dataclass(frozen=True)
class LegacyFeedback:
    scope: Scope
    source_id: str
    record_digest: str
    sanitized_text: str
    sentiment: str
    urgency_score: int
    department: str
    root_cause: str
    executive_action: str
    pr_draft: str | None
    early_warning: bool


@dataclass(frozen=True)
class IntegrationBatch:
    scoped: ScopedBatch
    legacy: tuple
    synthetic: bool = True


def record_digest(row):
    """Bind legacy fixture output to the exact authorized complaint snapshot."""
    scope=row["scope"]
    payload=dict(row,scope=[scope.tenant,scope.service,scope.channel])
    raw=json.dumps(payload,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def _valid_str(value,maximum=8000):
    return type(value) is str and len(value)<=maximum


def legacy_payload(record,row):
    """Validate already-normalized legacy contract and return unchanged fields.

    The legacy main rule is urgency_score>=8 OR sentiment==غاضب_جداً.
    We do not reproduce its AI inference or emulate its defaults for missing
    values. Invalid upstream data must be reviewed, not silently normalized.
    Synthetic PR drafts are limited to string or null in this lab.
    """
    if (type(record) is not LegacyFeedback or record.scope!=row["scope"]
            or record.source_id!=row["source_id"] or record.record_digest!=record_digest(row)
            or record.sanitized_text!=row["text"] or not _valid_str(record.sanitized_text)
            or type(record.sentiment) is not str or record.sentiment not in SENTIMENTS
            or type(record.urgency_score) is not int or not 1<=record.urgency_score<=10
            or type(record.department) is not str or record.department not in DEPARTMENTS
            or not _valid_str(record.root_cause) or not _valid_str(record.executive_action)
            or (record.pr_draft is not None and not _valid_str(record.pr_draft))
            or type(record.early_warning) is not bool
            or record.early_warning!=(record.urgency_score>=8 or record.sentiment=="غاضب_جداً")):
        raise ValueError("invalid legacy feedback contract")
    return {name:getattr(record,name) for name in (
        "sanitized_text","sentiment","urgency_score","department","root_cause",
        "executive_action","pr_draft","early_warning")}


def _align(batch,scope,roles,now,weekly_end):
    if (type(batch) is not IntegrationBatch or batch.synthetic is not True
            or type(batch.legacy) is not tuple or len(batch.legacy)>MAX_ROWS):
        raise ValueError("invalid integrated batch")
    rows,_,snapshot=_validate_batch(batch.scoped,scope,roles,now,weekly_end)
    intake=deduplicate(rows,scope.tenant)
    if intake["conflicts"]:
        # Can't know which conflicting version a legacy warning refers to.
        # Do not display an apparently complete individual warning report.
        raise ValueError("conflicting complaint snapshot")
    accepted={r["source_id"]:r for r in intake["rows"]}
    by_id={}
    for rec in batch.legacy:
        if type(rec) is not LegacyFeedback or rec.source_id not in accepted or rec.source_id in by_id:
            raise ValueError("legacy result not uniquely bound to current input")
        by_id[rec.source_id]=legacy_payload(rec,accepted[rec.source_id])
    # Copy validated row dictionaries and measured snapshot before returning
    # the feed. A later mutation of the provider-owned objects cannot change
    # the pipeline input after the legacy contract was bound.
    frozen=replace(batch.scoped,rows=tuple(rows),snapshot=snapshot)
    return frozen,intake["rows"],by_id


def parallel_review(principal,scope,now,*,memberships,grants,read_integrated,
                    audit_sink,audit_key,weekly_end=None):
    """Single authorized provider read with independent individual/group views.

    Missing legacy results are explicit unknowns. An isolated urgent cue or an
    admitted legacy warning is never suppressed by a quiet/abstaining group
    detector, and no cue invents a legacy urgency score. Caller-side identity,
    provider, clock, and audit must be trusted. Returned record references are
    pseudonyms; only fictional fixture data are accepted in the lab.
    """
    captured=[]
    def read(scope_arg,roles):
        batch=read_integrated(scope_arg,roles)
        frozen,rows,legacy=_align(batch,scope_arg,roles,now.astimezone(timezone.utc),weekly_end)
        captured.append((rows,legacy))
        return frozen
    result=scoped_run(principal,scope,now,memberships=memberships,grants=grants,
                      read_scoped=read,audit_sink=audit_sink,audit_key=audit_key,
                      mode="text",weekly_end=weekly_end)
    if len(captured)!=1:
        raise RuntimeError("integrated review unavailable")
    rows,legacy=captured[0]
    def token(domain,parts):
        raw=json.dumps(parts,ensure_ascii=False,separators=(",",":")).encode()
        return hmac.new(audit_key,domain.encode()+b"\x00"+raw,hashlib.sha256).hexdigest()
    scope_parts=[scope.tenant,scope.service,scope.channel]
    cases=[]
    for row in rows:
        old=legacy.get(row["source_id"])
        hint=assess_text(row["text"])
        kinds=sorted({s["kind"] for s in hint["signals"] if s["kind"] in SIGNALS})
        urgent=hint["priority"]=="urgent_review"
        # Only allowed normalized fields leave this review projection; raw
        # text, source IDs and open-ended legacy notes/drafts remain internal.
        preserved=None if old is None else {k:old[k] for k in
                    ("sentiment","urgency_score","department","early_warning")}
        flagged=None if old is None else old["early_warning"]
        cases.append(dict(record_token=token("integrated-record-v1",scope_parts+[row["source_id"]]),
                legacy=preserved,legacy_warning=flagged,legacy_available=old is not None,
                individual_text_cues=kinds,text_urgent_review=urgent,
                review_required=flagged is True or bool(kinds) or old is None,
                verified_severity=None,auto_alert=False))
    group=compare_result(result)
    missing=sum(not r["legacy_available"] for r in cases)
    legacy_warnings=sum(r["legacy_warning"] is True for r in cases)
    urgent_reviews=sum(r["text_urgent_review"] for r in cases)
    out=dict(policy=POLICY,synthetic=True,status="legacy_incomplete" if missing else "parallel_review_only",
             production_switch_authorized=False,auto_alert=False,auto_escalation=False,
             legacy_complete=missing==0,
             counts=dict(accepted=len(cases),legacy_available=len(cases)-missing,
                         legacy_missing=missing,known_legacy_warnings=legacy_warnings,
                         individual_urgent_review_cues=urgent_reviews,
                         combined_review_required=sum(r["review_required"] for r in cases)),
             cases=cases,group_review=group,accuracy_established=False)
    # Distinguish completion of the composed review from the nested pipeline
    # audit. Failure to persist this event prevents delivery.
    audit_sink(dict(action="integrated_review_access",timestamp=now.astimezone(timezone.utc).isoformat(),
                    scope_token=token("integrated-scope-v1",scope_parts),
                    principal_token=token("integrated-principal-v1",[principal]),outcome=out["status"]))
    return out
