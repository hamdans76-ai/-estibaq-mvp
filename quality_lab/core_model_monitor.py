"""Opt-in synthetic sentiment monitoring and supervised learning interlock.

No real review, identity, model provenance, population coverage or significance
is certified by these metadata checks. Never activates a model or trains on
monitor observations. The trusted caller independently pins the reference.
"""
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from itertools import islice
import json
import re

from quality_lab.core_eval_protocol import LABELS
from quality_lab.core_review_training import train_reviewed
from quality_lab.hybrid import normalize
from quality_lab.service_quality import Scope

POLICY = "sentiment-monitor-lab-v1"
DAYS = 7
MIN_CLASS = 20
MAX_ROWS = 10000
F1_DROP = .05
NEGATIVE_RECALL_DROP = .10
COVERAGE_DROP = .10
PREDICTION_TVD = .20
MIN_MACRO_F1 = .70
MIN_NEGATIVE_RECALL = .80
MIN_PREDICTION_COVERAGE = .80
HEX = re.compile(r"[0-9a-f]{64}\Z")
ABSTAIN = "abstain"


@dataclass(frozen=True)
class Window:
    scope: Scope
    start: date
    end: date
    model_version: str
    model_digest: str
    rows: tuple


def _bounded(rows):
    result = list(islice(rows, MAX_ROWS+1))
    if len(result) > MAX_ROWS:
        raise ValueError("observation bound exceeded")
    return result


def _token(value, maximum=200):
    return (isinstance(value, str) and 0 < len(value) <= maximum
            and value == value.strip())


def _digest(value):
    return isinstance(value, str) and HEX.fullmatch(value) is not None


def _time(value):
    if not isinstance(value, str):
        raise ValueError("aware timestamp required")
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.utcoffset() is None:
        raise ValueError("aware timestamp required")
    return stamp.astimezone(timezone.utc)


def _authorized(scope, tenant, roles):
    if (not isinstance(scope, Scope) or scope.tenant != tenant
            or not isinstance(roles, (set, frozenset)) or "analyst" not in roles):
        raise PermissionError("monitor scope denied")
    if not all(_token(x) for x in (scope.tenant, scope.service, scope.channel)):
        raise ValueError("invalid monitor scope")


def _window(window, now):
    if (not isinstance(window, Window) or not isinstance(window.scope, Scope)
            or type(window.start) is not date or type(window.end) is not date
            or window.end-window.start != timedelta(days=DAYS)
            or window.end > now.date() or not _token(window.model_version)
            or not _digest(window.model_digest) or not isinstance(window.rows, tuple)
            or not 1 <= len(window.rows) <= MAX_ROWS):
        raise ValueError("invalid completed monitor window")
    seen = [set(), set(), set()]
    rows = []
    for raw in window.rows:
        if (not isinstance(raw, dict) or raw.get("scope") != window.scope
                or raw.get("tenant") != window.scope.tenant
                or raw.get("is_test") is not True or raw.get("split") != "monitor_only"
                or raw.get("model_version") != window.model_version
                or raw.get("model_digest") != window.model_digest
                or raw.get("rights_confirmed") is not True
                or not all(_token(raw.get(k)) for k in ("id","group_id","provenance"))
                or not isinstance(raw.get("text"),str) or len(raw["text"])>2000):
            raise ValueError("invalid scoped observation")
        identity = (raw["id"],raw["group_id"],normalize(raw["text"]).strip())
        if any(not item or item in seen[i] for i,item in enumerate(identity)):
            raise ValueError("duplicate monitor ID, group or normalized text")
        for i,item in enumerate(identity):
            seen[i].add(item)
        stamp = _time(raw.get("observed_at"))
        if not window.start <= stamp.date() < window.end or stamp > now:
            raise ValueError("observation outside window")
        prediction = raw.get("prediction")
        if "prediction" not in raw or (prediction is not None and
                (not isinstance(prediction,str) or prediction not in LABELS)):
            raise ValueError("invalid prediction")
        label = raw.get("sentiment")
        reviewed = raw.get("reviewed")
        if reviewed is True:
            if (not isinstance(label,str) or label not in LABELS
                    or not _token(raw.get("reviewer_id"))):
                raise ValueError("invalid reviewed label metadata")
            reviewed_at = _time(raw.get("reviewed_at"))
            if not stamp <= reviewed_at <= now:
                raise ValueError("invalid review time")
        elif reviewed is False:
            if label is not None or raw.get("reviewer_id") is not None or raw.get("reviewed_at") is not None:
                raise ValueError("unreviewed observation has label metadata")
            reviewed_at = None
        else:
            raise ValueError("explicit review state required")
        rows.append(dict(id=raw["id"],group_id=raw["group_id"],text=raw["text"],
                         provenance=raw["provenance"],prediction=prediction,
                         sentiment=label,reviewed=reviewed,reviewer_id=raw.get("reviewer_id"),
                         observed_at=stamp.isoformat(),
                         reviewed_at=reviewed_at.isoformat() if reviewed_at else None))
    return sorted(rows,key=lambda r:r["id"]),seen


def _fingerprint(window, rows):
    manifest=dict(policy=POLICY,scope=[window.scope.tenant,window.scope.service,window.scope.channel],
                  start=window.start.isoformat(),end=window.end.isoformat(),
                  model_version=window.model_version,model_digest=window.model_digest,rows=rows)
    return sha256(json.dumps(manifest,sort_keys=True,separators=(",",":"),
                             ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def reference_fingerprint(reference, *, tenant, roles, now):
    """Compute the manifest pin for external retention before monitoring."""
    if not isinstance(reference,Window):
        raise ValueError("monitor window required")
    _authorized(reference.scope,tenant,roles)
    if not isinstance(now,datetime) or now.utcoffset() is None:
        raise ValueError("aware time required")
    rows,_=_window(reference,now.astimezone(timezone.utc))
    return _fingerprint(reference,rows)


def _metrics(rows):
    n=len(rows)
    predicted=Counter(r["prediction"] if r["prediction"] is not None else ABSTAIN for r in rows)
    labels=Counter(r["sentiment"] for r in rows if r["reviewed"])
    summary=dict(n=n, reviewed=sum(labels.values()), label_support=dict.fromkeys(sorted(LABELS),0),
                 prediction_counts={label:predicted[label] for label in (*sorted(LABELS),ABSTAIN)},
                 prediction_coverage=(n-predicted[ABSTAIN])/n,
                 macro_f1=None,negative_recall=None)
    summary["label_support"].update(labels)
    # Refuse partial labels and small per-class samples, not just total N.
    if sum(labels.values())!=n or any(labels[lab]<MIN_CLASS for lab in LABELS):
        return summary
    f1=[]
    for label in sorted(LABELS):
        tp=sum(r["sentiment"]==label and r["prediction"]==label for r in rows)
        fp=sum(r["sentiment"]!=label and r["prediction"]==label for r in rows)
        fn=labels[label]-tp  # abstentions count as false negatives
        f1.append(2*tp/(2*tp+fp+fn))
        if label=="negative":
            summary["negative_recall"]=tp/labels[label]
    summary["macro_f1"]=sum(f1)/len(f1)
    return summary


def monitor(reference,current,*,tenant,roles,now,active_version,active_digest,pinned_reference):
    """Return diagnostics only; review gate never certifies production or humans."""
    if not isinstance(reference,Window) or not isinstance(current,Window):
        raise ValueError("monitor windows required")
    _authorized(reference.scope,tenant,roles)
    _authorized(current.scope,tenant,roles)
    if reference.scope != current.scope:
        raise PermissionError("monitor scope mismatch")
    if not isinstance(now,datetime) or now.utcoffset() is None:
        raise ValueError("aware time required")
    now=now.astimezone(timezone.utc)
    if (not _token(active_version) or not _digest(active_digest) or not _digest(pinned_reference)
            or any((w.model_version,w.model_digest)!=(active_version,active_digest)
                   for w in (reference,current))):
        raise ValueError("active model mismatch")
    a,seen_a=_window(reference,now)
    b,seen_b=_window(current,now)
    if reference.end!=current.start or any(x&y for x,y in zip(seen_a,seen_b)):
        raise ValueError("nonadjacent windows or overlapping monitor cases")
    if _fingerprint(reference,a)!=pinned_reference:
        raise ValueError("reference pin mismatch")
    x,y=_metrics(a),_metrics(b)
    tvd=sum(abs(x["prediction_counts"][k]/x["n"]-y["prediction_counts"][k]/y["n"])
            for k in x["prediction_counts"])/2
    coverage_drop=x["prediction_coverage"]-y["prediction_coverage"]
    flags=[]
    def threshold(value,limit,flag):
        if value+1e-12>=limit:
            flags.append(flag)
    threshold(tvd,PREDICTION_TVD,"prediction_distribution_shift")
    threshold(coverage_drop,COVERAGE_DROP,"prediction_coverage_drop")
    complete=x["macro_f1"] is not None and y["macro_f1"] is not None
    f1_drop=recall_drop=None
    if complete:
        f1_drop=x["macro_f1"]-y["macro_f1"]
        recall_drop=x["negative_recall"]-y["negative_recall"]
        threshold(f1_drop,F1_DROP,"macro_f1_drop")
        threshold(recall_drop,NEGATIVE_RECALL_DROP,"negative_recall_drop")
        # Equal but poor cohorts are not a healthy monitoring result.
        if min(x["macro_f1"],y["macro_f1"])+1e-12<MIN_MACRO_F1:
            flags.append("macro_f1_below_lab_floor")
        if min(x["negative_recall"],y["negative_recall"])+1e-12<MIN_NEGATIVE_RECALL:
            flags.append("negative_recall_below_lab_floor")
    if min(x["prediction_coverage"],y["prediction_coverage"])+1e-12<MIN_PREDICTION_COVERAGE:
        flags.append("prediction_coverage_below_lab_floor")
    status=("insufficient_evidence" if not complete else
            "review_required" if flags else "no_threshold_breach")
    return dict(policy=POLICY,synthetic=True,model_version=active_version,
                reference_digest=pinned_reference,current_digest=_fingerprint(current,b),
                reference=x,current=y,
                prediction_tvd=tvd,prediction_coverage_drop=coverage_drop,
                macro_f1_drop=f1_drop,negative_recall_drop=recall_drop,
                flags=flags,status=status,training_gate_open=status=="no_threshold_breach",
                human_review_established=False,representativeness_established=False,
                significance_established=False,auto_train=False,auto_activate=False)


def train_monitored(root,state,version,records,holdout,baseline_predict,*,tenant,roles,now,
                    active_digest,reference,current,pinned_reference):
    """Explicit guarded lab training path; legacy training API is unchanged."""
    if not isinstance(roles,(set,frozenset)) or "model_reviewer" not in roles:
        raise PermissionError("model reviewer required")
    if not isinstance(reference,Window) or not isinstance(current,Window):
        raise ValueError("monitor windows required")
    _authorized(reference.scope,tenant,roles)
    _authorized(current.scope,tenant,roles)
    if reference.scope!=current.scope:
        raise PermissionError("monitor scope mismatch")
    # Retain a private snapshot so later training iterators cannot mutate the
    # reviewed cohorts between the first gate and the overlap checks.
    def snapshot(window):
        if not isinstance(window.rows,tuple) or not 1<=len(window.rows)<=MAX_ROWS:
            raise ValueError("invalid monitor window")
        return replace(window,rows=tuple(dict(r) if isinstance(r,dict) else r for r in window.rows))
    reference,current=snapshot(reference),snapshot(current)
    result=monitor(reference,current,tenant=tenant,roles=roles,now=now,
                   active_version=state.active,active_digest=active_digest,
                   pinned_reference=pinned_reference)
    if not result["training_gate_open"]:
        raise ValueError("monitor gate blocked: "+result["status"])
    records,holdout=_bounded(records),_bounded(holdout)
    _,a=_window(reference,now.astimezone(timezone.utc))
    _,b=_window(current,now.astimezone(timezone.utc))
    excluded=[x|y for x,y in zip(a,b)]
    # Scope and monitor exclusion checked even before the old preparation API.
    for partition,split in ((records,"training_only"),(holdout,"independent_holdout")):
        for row in partition:
            if (not isinstance(row,dict) or row.get("scope")!=reference.scope
                    or row.get("tenant")!=tenant or row.get("is_test") is not True
                    or row.get("split")!=split
                    or row.get("reviewed") is not True or row.get("rights_confirmed") is not True
                    or not all(_token(row.get(k)) for k in ("id","group_id","provenance","reviewer_id"))
                    or not isinstance(row.get("sentiment"),str) or row["sentiment"] not in LABELS
                    or not isinstance(row.get("text"),str) or not 0<len(row["text"])<=2000):
                raise ValueError("invalid guarded training partition")
            identity=(row["id"],row["group_id"],normalize(row["text"]).strip())
            if any(not item or item in excluded[i] for i,item in enumerate(identity)):
                raise ValueError("monitor observation cannot train or evaluate candidate")
    # Pass only required reviewed-label fields; drop caller-supplied model
    # predictions and other metadata from the legacy path's holdout hash.
    keys=("id","group_id","text","provenance","reviewer_id","tenant","is_test",
          "reviewed","rights_confirmed","split","sentiment")
    def clean(rows):
        return [{k:row[k] for k in keys} for row in rows]
    job=train_reviewed(root,state,version,clean(records),clean(holdout),
                       baseline_predict,tenant=tenant)
    return dict(job,monitor_status=result["status"],monitor_policy=POLICY,
                monitor_reference_digest=result["reference_digest"],
                monitor_current_digest=result["current_digest"],auto_activate=False)
