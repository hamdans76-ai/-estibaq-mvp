"""Provisional Stage 9: offline evidence gate, never deployment or approval.

The caller must obtain the complete latest-attempt metadata/log summaries from
the authenticated GitHub connector and independently retain its canonical digest.
A structural check and a checksum do not authenticate a self-authored capture.
No network calls, secrets, real review pairs, or release actions.
"""
from datetime import datetime,timedelta,timezone
import argparse
import hashlib
import json
import re
from pathlib import Path

REPO="hamdans76-ai/-estibaq-mvp"
BRANCH="feature/estibaq-ai-core-v2"
SCHEMA="estibaq-readiness-capture-v1"
MAX_BYTES=256_000
MAX_AGE=timedelta(hours=24)  # proposed conservative lab freshness policy
SHA=re.compile(r"[0-9a-f]{40}\Z")
DIGEST=re.compile(r"[0-9a-f]{64}\Z")
MODEL_REVISION="694b61558aea4ae2512ed8d0e189d5cf8adc2259"
SNAPSHOT="883e7952b66cb76e41c8df8151376d305df45bed60cd5e124baa57d062a5539b"
WORKFLOWS={
    "regression":(".github/workflows/core-v2-regression.yml","Estibaq V2 regression","regression",
                  ("Run python -m unittest discover -v","Run python -m compileall -q quality_lab",
                   "Run python -m quality_lab.core_challenge_eval")),
    "browser":(".github/workflows/core-v2-browser.yml","Estibaq V2 browser","browser",
               ("Run PYTHONPATH=. python -m streamlit run quality_lab/core_pipeline_preview.py --server.headless true --server.address 127.0.0.1 > /tmp/estibaq.log 2>&1 &",
                "Stage H institutional pilot preview")),
    "security":(".github/workflows/core-v2-security-audit.yml","Estibaq V2 security audit","audit",
                ("Dependency vulnerability audit","Static code audit")),
    "rls":(".github/workflows/core-v2-rls-lab.yml","Estibaq V2 RLS lab","rls",
           ("Run psql -h 127.0.0.1 -U postgres -d estibaq_lab -f quality_lab/core_rls_lab.sql",)),
}


def _canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()


def capture_digest(value):
    raw=_canonical(value)
    if len(raw)>MAX_BYTES:
        raise ValueError("evidence capture exceeds size limit")
    return hashlib.sha256(raw).hexdigest()


def _time(value):
    if not isinstance(value,str):
        raise ValueError("timestamp required")
    d=datetime.fromisoformat(value.replace("Z","+00:00"))
    if d.utcoffset() is None:
        raise ValueError("timezone required")
    return d.astimezone(timezone.utc)


def _positive_int(value):
    return type(value) is int and value>0


def _hex(value,pattern):
    return isinstance(value,str) and pattern.fullmatch(value) is not None


def _fresh(value,as_of):
    return as_of-MAX_AGE<=value<=as_of


def _gate(status,reason,run=None,job=None):
    result=dict(status=status,reason=reason)
    if run is not None:
        result["run_id"]=run
    if job is not None:
        result["job_id"]=job
    return result


def _validate_workflow(capture,key,candidate,as_of):
    """Validate exact candidate/repo/branch, latest attempt, required job/steps."""
    path,name,job_name,required=WORKFLOWS[key]
    # PostgreSQL RLS lab does not use Python; verify its actual container setup.
    prerequisites=("Run actions/checkout@v4",)
    if key=="rls":
        prerequisites+=("Initialize containers",)
    else:
        prerequisites+=("Run actions/setup-python@v5",)
    setup={
        "regression":("Run python -m pip install -r quality_lab/requirements-core-v2-lock.txt",),
        "browser":("Run pip install streamlit playwright","Run python -m playwright install --with-deps chromium"),
        "security":("Run /tmp/estibaq-audit/bin/pip install -r quality_lab/requirements-core-v2-lock.txt",
                    "Run /tmp/estibaq-audit/bin/pip freeze > /tmp/estibaq-resolved.txt",
                    "Run pip install pip-audit==2.10.1 bandit==1.9.4"),
        "rls":(),
    }[key]
    matching=[r for r in capture["runs"] if isinstance(r,dict) and r.get("path")==path]
    if len(matching)!=1:
        return None,_gate("blocked","missing_or_ambiguous_workflow")
    r=matching[0]
    rid=r.get("id")
    if (not _positive_int(rid) or r.get("name")!=name or r.get("repository")!=REPO
            or r.get("head_repository")!=REPO or r.get("head_branch")!=BRANCH
            or r.get("head_sha")!=candidate or r.get("event")!="push"
            or not _positive_int(r.get("run_attempt"))):
        return None,_gate("blocked","workflow_identity_mismatch")
    if r.get("status")!="completed":
        return None,_gate("blocked","workflow_not_completed",rid)
    if r.get("conclusion") not in {"success","failure"}:
        return None,_gate("blocked","workflow_invalid_conclusion",rid)
    try:
        started=_time(r["run_started_at"])
        updated=_time(r["updated_at"])
        if not started<=updated or not _fresh(updated,as_of) or updated>_time(capture["captured_at"]):
            raise ValueError()
    except (KeyError,ValueError,TypeError,OverflowError):
        return None,_gate("blocked","workflow_missing_stale_or_future_timestamp",rid)
    jobs=r.get("jobs")
    if (type(jobs) is not list or len(jobs)!=1 or type(r.get("total_jobs")) is not int
            or r["total_jobs"]!=1 or type(jobs[0]) is not dict):
        return None,_gate("blocked","missing_or_ambiguous_job",rid)
    j=jobs[0]
    jid=j.get("id")
    if (not _positive_int(jid) or j.get("name")!=job_name or j.get("run_id")!=rid
            or not _positive_int(j.get("run_attempt")) or j["run_attempt"]!=r["run_attempt"]
            or j.get("head_sha")!=candidate
            or j.get("status")!="completed" or j.get("conclusion")!=r["conclusion"]):
        return None,_gate("blocked","job_identity_or_conclusion_mismatch",rid)
    try:
        if not started<=_time(j["started_at"])<=_time(j["completed_at"])<=updated:
            raise ValueError()
    except (KeyError,ValueError,TypeError,OverflowError):
        return None,_gate("blocked","job_timestamp_mismatch",rid,jid)
    steps=j.get("steps")
    if type(steps) is not list or not 1<=len(steps)<=100:
        return None,_gate("blocked","missing_job_steps",rid,jid)
    by_name={}
    for s in steps:
        if (type(s) is not dict or not isinstance(s.get("name"),str)
                or s["name"] in by_name or s.get("status")!="completed"
                or s.get("conclusion") not in {"success","failure","skipped"}):
            return None,_gate("blocked","invalid_or_ambiguous_step",rid,jid)
        by_name[s["name"]]=s["conclusion"]
    if any(n not in by_name for n in required):
        return None,_gate("blocked","required_step_missing",rid,jid)
    if any(by_name.get(n)!="success" for n in prerequisites+setup):
        return None,_gate("blocked","required_setup_step_not_successful",rid,jid)
    failure_names={s for s,v in by_name.items() if v=="failure"}
    if (r["conclusion"]=="success" and failure_names) or (r["conclusion"]=="failure" and not failure_names):
        return None,_gate("blocked","step_workflow_contradiction",rid,jid)
    if key!="security":
        if r["conclusion"]!="success" or any(by_name[n]!="success" for n in required):
            return None,_gate("blocked","required_workflow_or_step_failed",rid,jid)
    elif failure_names-set(required):
        return None,_gate("blocked","security_setup_or_unexpected_step_failed",rid,jid)
    summary=j.get("log_summary")
    if type(summary) is not dict:
        return None,_gate("blocked","missing_log_summary",rid,jid)
    return (r,j,by_name,summary),None


def _technical(capture,candidate,as_of):
    gates={}
    for key in WORKFLOWS:
        checked,error=_validate_workflow(capture,key,candidate,as_of)
        if error:
            if key=="security":
                gates["static_analysis"]=dict(error)
                gates["dependency_audit"]=dict(error)
            else:
                gates[key]=error
            continue
        r,j,steps,log=checked
        rid,jid=r["id"],j["id"]
        if key=="regression":
            ok=_positive_int(log.get("test_executions")) and log.get("unittest_ok") is True
            gate=_gate("passed" if ok else "blocked",
                       "reported_regression_pass" if ok else "missing_positive_test_log",rid,jid)
            if ok:
                gate["test_executions"]=log["test_executions"]
            gates[key]=gate
        elif key=="browser":
            ok=log.get("stage_h_viewports")==["1280x800","390x844"]
            gates[key]=_gate("passed" if ok else "blocked",
                             "reported_desktop_mobile_pass" if ok else "missing_viewport_log",rid,jid)
        elif key=="rls":
            ok=log.get("rls_lab_pass") is True
            gates[key]=_gate("passed" if ok else "blocked",
                             "reported_isolated_rls_pass" if ok else "missing_rls_log_marker",rid,jid)
        else:
            static=(steps["Static code audit"]=="success" and
                    type(log.get("static_findings")) is int and log["static_findings"]==0)
            dep=(steps["Dependency vulnerability audit"]=="success" and
                 type(log.get("dependency_findings")) is int and log["dependency_findings"]==0)
            gates["static_analysis"]=_gate("passed" if static else "blocked",
                                        "reported_zero_static_findings" if static else "static_audit_not_clear",rid,jid)
            gates["dependency_audit"]=_gate("passed" if dep else "blocked",
                                        "reported_zero_dependency_findings" if dep else "dependency_audit_not_clear",rid,jid)
    return gates


def _holdout(claim,candidate):
    # External independent review/provenance and task-specific acceptance are not
    # implemented by this lab validator. Even structurally complete metadata
    # cannot certify the author/reviewer identities or correctness of evidence.
    if claim is None:
        return _gate("blocked","no_independent_holdout_evidence")
    if type(claim) is not dict:
        return _gate("blocked","invalid_holdout_metadata")
    count=claim.get("n")
    label_counts=claim.get("label_counts")
    if (claim.get("candidate")!=candidate or claim.get("kind")!="independent_saudi_complaint_holdout"
            or not _positive_int(count) or count<200 or claim.get("procedure_pilot") is not False
            or claim.get("pilot_size_met") is not True
            or claim.get("model_revision")!=MODEL_REVISION or claim.get("model_snapshot_sha256")!=SNAPSHOT
            or claim.get("model_weights_verified") is not True or claim.get("embedding_dimensions")!=1024
            or not all(_hex(claim.get(k),DIGEST) for k in ("manifest_sha256","gold_sha256","aggregate_sha256",
                                                            "provenance_attestation_sha256"))
            or type(label_counts) is not dict or set(label_counts)!={"same_issue","different_issue","uncertain"}
            or any(type(v) is not int or v<0 for v in label_counts.values())
            or sum(label_counts.values())!=count or label_counts["same_issue"]<100
            or label_counts["different_issue"]<1 or label_counts["different_issue"]+label_counts["uncertain"]<100):
        return _gate("blocked","unqualified_or_mismatched_holdout_metadata")
    return _gate("blocked","external_independent_provenance_and_acceptance_not_verified")


def assess(capture,*,candidate,pinned_digest,as_of):
    """Return diagnostic only. Invalid or stale capture raises, never passes."""
    if not _hex(candidate,SHA) or not _hex(pinned_digest,DIGEST):
        raise ValueError("trusted candidate and independent capture digest required")
    if (not isinstance(as_of,datetime) or as_of.utcoffset() is None):
        raise ValueError("trusted aware evaluation time required")
    as_of=as_of.astimezone(timezone.utc)
    if type(capture) is not dict:
        raise ValueError("untrusted or mismatched capture")
    raw=_canonical(capture)
    if len(raw)>MAX_BYTES or hashlib.sha256(raw).hexdigest()!=pinned_digest:
        raise ValueError("untrusted or mismatched capture")
    capture=json.loads(raw)
    if (set(capture)!={"schema","repository","branch","candidate","captured_at","runs","holdout"}
            or capture["schema"]!=SCHEMA or capture["repository"]!=REPO or capture["branch"]!=BRANCH
            or capture["candidate"]!=candidate or type(capture["runs"]) is not list
            or len(capture["runs"])>20 or not _fresh(_time(capture["captured_at"]),as_of)):
        raise ValueError("untrusted, stale or mismatched capture")
    # Reject a reused run or job ID across workflows; one run cannot certify two paths.
    ids=[];job_ids=[]
    for r in capture["runs"]:
        if type(r) is not dict or not _positive_int(r.get("id")):
            raise ValueError("invalid workflow collection")
        ids.append(r["id"])
        if isinstance(r.get("jobs"),list):
            job_ids.extend(j.get("id") for j in r["jobs"] if isinstance(j,dict) and _positive_int(j.get("id")))
    if len(set(ids))!=len(ids) or len(set(job_ids))!=len(job_ids):
        raise ValueError("duplicate run or job identity")
    gates=_technical(capture,candidate,as_of)
    technical_complete=all(g["status"]=="passed" for g in gates.values())
    gates["independent_holdout"]=_holdout(capture["holdout"],candidate)
    for gate,reason in (
        ("institutional_authentication","external_identity_and_role_verification_pending"),
        ("operational_recovery","production_disaster_recovery_not_certified"),
        ("field_pilot","separate_field_authorization_and_actual_evidence_pending"),
        ("data_governance","rights_privacy_retention_and_key_controls_pending"),
        ("release_decision","separate_user_release_decision_required"),
    ):
        gates[gate]=_gate("blocked",reason)
    return dict(candidate=candidate,capture_sha256=pinned_digest,
                status="not_release_ready",technical_evidence_complete=technical_complete,
                release_authorized=False,commercial_readiness_established=False,gates=gates)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("candidate","evidence","pinned-digest","as-of"):
        parser.add_argument("--"+name,required=True)
    args=parser.parse_args()
    try:
        with Path(args.evidence).open("rb") as f:
            raw=f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:
            raise ValueError()
        result=assess(json.loads(raw),candidate=args.candidate,pinned_digest=args.pinned_digest,
                      as_of=_time(args.as_of))
    except (ValueError,TypeError,KeyError,OSError,OverflowError,RecursionError):
        parser.exit(2,"Evidence validation blocked; no release approval.\n")
    print(json.dumps(result,sort_keys=True))
    return 1  # This provisional validator never authorizes a release.


if __name__=="__main__":
    raise SystemExit(main())
