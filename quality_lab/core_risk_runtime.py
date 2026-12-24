"""Real execution selection between the two existing LOCAL lab risk engines.

Legacy here means the structured risk adapter, not the hosted GPT model.
Candidate is the rule-only text risk adapter, not BGE-M3 or a trained model.
Both consume one authorized synthetic snapshot in parallel mode. Never send
alerts, persist customer data, call model APIs, or claim serving approval.
"""
import hashlib
import hmac
import json
from datetime import datetime, timezone

from quality_lab.core_gradual_integration import _align, SIGNALS
from quality_lab.core_scoped_pipeline import _authorize
from quality_lab.core_engine_review import _counts
from quality_lab.core_severity import assess_text
from quality_lab.core_risk import assess as structured_risk
from quality_lab.core_text_risk import review_text_risk as text_risk
from qeu_monitoring import parse_stamp

RISK_MODES=frozenset({"legacy_structured","parallel_risk","candidate_text"})


def execute_risk(principal,scope,now,*,memberships,grants,read_integrated,
                 audit_sink,audit_key,mode):
    if (type(mode) is not str or mode not in RISK_MODES
            or not isinstance(now,datetime) or now.utcoffset() is None
            or type(audit_key) is not bytes or len(audit_key)<32
            or not callable(read_integrated) or not callable(audit_sink)):
        raise ValueError("invalid trusted risk runtime")
    now=now.astimezone(timezone.utc)
    roles=_authorize(principal,scope,now,memberships,grants)
    def token(domain,parts):
        raw=json.dumps(parts,ensure_ascii=False,separators=(",",":")).encode()
        return hmac.new(audit_key,domain.encode()+b"\x00"+raw,hashlib.sha256).hexdigest()
    parts=[scope.tenant,scope.service,scope.channel]
    def audit(outcome):
        audit_sink(dict(action="local_risk_execution",timestamp=now.isoformat(),
                        scope_token=token("risk-runtime-scope-v1",parts),
                        principal_token=token("risk-runtime-principal-v1",[principal]),
                        mode=mode,outcome=outcome))
    audit("authorized")
    try:
        frozen,rows,legacy=_align(read_integrated(scope,roles),scope,roles,now,None)
        # Invalid timestamps cannot be bypassed by choosing the older adapter.
        for row in frozen.rows:
            stamp=parse_stamp(row["published_at"])
            if stamp.utcoffset() is None:
                raise ValueError("invalid complaint timestamp")
        old=None
        candidate=None
        executed=[]
        if mode in ("legacy_structured","parallel_risk"):
            result=structured_risk([dict(r) for r in rows],scope.tenant,now)
            known,unmapped=_counts(result["patterns"],text=False)
            old=dict(status="review_only",candidates=[known[k] for k in sorted(known)],
                     unmapped_candidate_groups=unmapped)
            executed.append("legacy_structured")
        if mode in ("candidate_text","parallel_risk"):
            executed.append("candidate_text")
            try:
                result=text_risk([dict(r) for r in frozen.rows],scope,now,
                                 tenant=scope.tenant,roles=roles)
                if (result.get("status")!="review_only" or result.get("synthetic") is not True
                        or result.get("review_only") is not True
                        or any(result.get(k) is not False for k in
                               ("auto_alert","auto_escalation","forecast","human_verified"))):
                    raise ValueError("candidate unavailable")
                daily=result["daily"]
                known,_=_counts(daily["review_candidates"],text=True)
                candidate=dict(status="review_only",candidates=[known[k] for k in sorted(known)],
                               scoped_records=daily["scoped_records"],abstained=daily["abstained"])
            except Exception:
                if mode!="parallel_risk":
                    raise RuntimeError("candidate risk unavailable") from None
                # Shadow failure must not interrupt the legacy review; do not
                # conceal it as a negative result or allow candidate promotion.
                candidate=dict(status="unavailable",candidates=None,scoped_records=None,abstained=None)
        cases=[]
        for row in rows:
            ref=legacy.get(row["source_id"])
            warning=None if ref is None else ref["early_warning"]
            cue=assess_text(row["text"])
            kinds=sorted({s["kind"] for s in cue["signals"] if s["kind"] in SIGNALS})
            cases.append(dict(record_token=token("risk-runtime-record-v1",parts+[row["source_id"]]),
                              legacy_warning=warning,legacy_available=ref is not None,
                              individual_text_cues=kinds,
                              review_required=warning is True or bool(kinds) or ref is None))
        complete=all(c["legacy_available"] for c in cases)
        status="degraded_shadow" if candidate and candidate["status"]=="unavailable" else "review_only"
        # Empty input cannot establish a successful shadow rehearsal.
        shadow=(mode=="parallel_risk" and status=="review_only" and complete and bool(cases))
        out=dict(policy="local-risk-execution-lab-v1",synthetic=True,review_only=True,
                 production_switch_authorized=False,auto_alert=False,auto_escalation=False,
                 accuracy_established=False,runtime_mode=mode,executed_arms=executed,status=status,
                 legacy_structured=old,candidate_text=candidate,legacy_complete=complete,
                 counts=dict(accepted=len(cases),known_legacy_warnings=sum(c["legacy_warning"] is True for c in cases),
                             legacy_missing=sum(not c["legacy_available"] for c in cases)),
                 cases=cases,shadow_rehearsal_complete=shadow)
    except Exception:
        audit("error")
        raise RuntimeError("local risk review unavailable") from None
    audit(status)
    return out
