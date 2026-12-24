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
from quality_lab.core_urgency_protocol import (
    POLICY as URGENCY_POLICY, DOMAINS, LABELS, MIN_COUNTS, MIN_PER_DOMAIN,
    TOTAL_TARGET, MAX_CASES, LEGACY_MAIN, wilson_lower,
)

REPO="hamdans76-ai/-estibaq-mvp"
BRANCH="feature/estibaq-ai-core-v2"
SCHEMA="estibaq-readiness-capture-v1"
SCHEMA_V2="estibaq-readiness-capture-v2"
SCHEMA_V3="estibaq-readiness-capture-v3"
SCHEMA_V4="estibaq-readiness-capture-v4"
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


# Exact identities of the audited local switch/checkpoint suite, not an
# assertion that the real hosted legacy/candidate models were exercised.
LOCAL_INTEGRATION_TESTS=frozenset({
    "test_core_review_policy_store.PolicyStoreTests.test_authentic_old_file_cannot_replay_against_latest_pin",
    "test_core_review_policy_store.PolicyStoreTests.test_external_change_during_provider_denies_delivery",
    "test_core_review_policy_store.PolicyStoreTests.test_failure_after_replace_requires_operator_recovery",
    "test_core_review_policy_store.PolicyStoreTests.test_failure_before_write_preserves_prior_state",
    "test_core_review_policy_store.PolicyStoreTests.test_missing_file_and_symlink_fail_closed",
    "test_core_review_policy_store.PolicyStoreTests.test_provisioning_does_not_overwrite",
    "test_core_review_policy_store.PolicyStoreTests.test_restart_preserves_legacy_and_monotonic_rollback",
    "test_core_review_policy_store.PolicyStoreTests.test_separate_python_process_loads_state",
    "test_core_review_policy_store.PolicyStoreTests.test_stale_pin_and_missing_pin_cannot_start",
    "test_core_review_policy_store.PolicyStoreTests.test_stale_writer_and_http_fail_before_provider",
    "test_core_review_policy_store.PolicyStoreTests.test_tampering_even_with_new_untrusted_digest",
    "test_core_review_policy_store.PolicyStoreTests.test_wrong_key_and_scope_binding_rejected",
    "test_core_review_recovery.RecoveryTests.test_actual_process_exit_after_policy_replace_finalizes_prepared",
    "test_core_review_recovery.RecoveryTests.test_actual_process_exit_before_policy_replace_aborts_prepared",
    "test_core_review_recovery.RecoveryTests.test_authentic_old_policy_or_anchor_alone_cannot_replay",
    "test_core_review_recovery.RecoveryTests.test_cooperating_writer_cannot_commit_during_final_delivery",
    "test_core_review_recovery.RecoveryTests.test_explicit_missing_file_restore_only_from_settled_checkpoint",
    "test_core_review_recovery.RecoveryTests.test_failed_return_after_finalize_recovers_latest",
    "test_core_review_recovery.RecoveryTests.test_missing_checkpoint_cannot_adopt_authentic_policy",
    "test_core_review_recovery.RecoveryTests.test_normal_switch_and_revision_preserved_on_restart",
    "test_core_review_recovery.RecoveryTests.test_pending_missing_policy_never_guesses",
    "test_core_review_recovery.RecoveryTests.test_provision_failure_requires_explicit_restore_and_no_overwrite",
    "test_core_review_recovery.RecoveryTests.test_stale_writer_and_change_during_read_fail_closed",
    "test_core_review_recovery.RecoveryTests.test_symlinked_anchor_cannot_be_recovered",
    "test_core_review_recovery.RecoveryTests.test_tampered_anchor_rejected_even_when_policy_authentic",
    "test_core_review_recovery.RecoveryTests.test_tampered_policy_not_overwritten_by_recovery",
    "test_core_review_recovery.RecoveryTests.test_wrong_key_scope_and_directory_not_accepted",
    "test_core_risk_runtime.RiskRuntimeTests.test_actual_invocations_and_results_before_parallel_candidate_rollback",
    "test_core_risk_runtime.RiskRuntimeTests.test_candidate_failure_no_silent_fallback_then_explicit_rollback",
    "test_core_risk_runtime.RiskRuntimeTests.test_candidate_only_preserves_individual_warning_and_unknown",
    "test_core_risk_runtime.RiskRuntimeTests.test_degraded_shadow_invalidates_previous_ready_result",
    "test_core_risk_runtime.RiskRuntimeTests.test_direct_promotion_and_promotion_without_shadow_rejected",
    "test_core_risk_runtime.RiskRuntimeTests.test_durable_switch_restart_and_explicit_rollback",
    "test_core_risk_runtime.RiskRuntimeTests.test_failed_synchronous_delivery_does_not_qualify_shadow",
    "test_core_risk_runtime.RiskRuntimeTests.test_foreign_provider_mixed_row_rejected_before_both_engines",
    "test_core_risk_runtime.RiskRuntimeTests.test_http_client_cannot_choose_mode_or_trigger_transition",
    "test_core_risk_runtime.RiskRuntimeTests.test_incomplete_or_empty_legacy_snapshot_does_not_qualify_shadow",
    "test_core_risk_runtime.RiskRuntimeTests.test_inflight_configuration_change_and_revoked_session_reject_delivery",
    "test_core_risk_runtime.RiskRuntimeTests.test_invalid_timestamp_cannot_be_bypassed_by_rollback",
    "test_core_risk_runtime.RiskRuntimeTests.test_legacy_failure_in_shadow_does_not_silently_use_candidate",
    "test_core_risk_runtime.RiskRuntimeTests.test_no_raw_data_or_production_flags_in_any_mode",
    "test_core_risk_runtime.RiskRuntimeTests.test_scope_denial_prevents_engine_and_provider_invocation",
    "test_core_risk_runtime.RiskRuntimeTests.test_shadow_eligibility_must_be_reestablished_after_restart",
    "test_core_risk_runtime.RiskRuntimeTests.test_shadow_failure_keeps_known_warning_and_blocks_switch",
    "test_core_risk_runtime.RiskRuntimeTests.test_view_gateway_cannot_use_actual_risk_modes",
})
LOCAL_TEST_PREFIXES=frozenset({
    "test_core_review_policy_store.PolicyStoreTests",
    "test_core_review_recovery.RecoveryTests",
    "test_core_risk_runtime.RiskRuntimeTests",
})
LOCAL_ID=re.compile(r"[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*\.test_[A-Za-z0-9_]+\Z")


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
    if key=="security" and capture.get("schema") in (SCHEMA_V3,SCHEMA_V4):
        setup+=("Run python -m venv /tmp/estibaq-audit",
                "Upgrade isolated audit environment installers",
                "Enumerate every installed runtime dependency including installer tools",
                "Run python -m pip install --upgrade 'pip==26.2' 'setuptools==84.1.0'")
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


def _complete_audit_coverage(log):
    """Check the normalized exhaustive-audit log summary, not its provenance."""
    coverage=log.get("audit_coverage")
    counts={"enumerated_packages","audited_packages","skipped_packages",
            "missing_packages","unexpected_packages","vulnerable_rows"}
    if (type(coverage) is not dict or set(coverage)!=counts|{"pip_check_ok"}
            or any(type(coverage[k]) is not int or coverage[k]<0 for k in counts)
            or coverage["pip_check_ok"] is not True
            or not _positive_int(coverage["enumerated_packages"])
            or coverage["enumerated_packages"]!=coverage["audited_packages"]
            or any(coverage[k]!=0 for k in ("skipped_packages","missing_packages","unexpected_packages"))
            or type(log.get("dependency_findings")) is not int
            or log["dependency_findings"]!=coverage["vulnerable_rows"]):
        return None
    ids=log.get("dependency_vulnerability_ids")
    if (type(ids) is not list or any(not isinstance(x,str) or not x.strip() for x in ids)
            or len(set(ids))!=len(ids) or len(ids)>coverage["vulnerable_rows"]
            or bool(ids)!=bool(coverage["vulnerable_rows"])):
        return None
    return coverage


def _local_integration(log,rid,jid):
    """Check distinct named successful executions against a frozen suite contract.

    The actual raw log digest and capture must be obtained independently by the
    reviewer. This checks normalized log structure, not provenance or code truth.
    """
    denied=_gate("blocked","named_local_integration_evidence_incomplete",rid,jid)
    rows=log.get("local_integration_tests")
    if (not _hex(log.get("regression_log_sha256"),DIGEST) or type(rows) is not list
            or not _positive_int(log.get("test_executions"))
            or not len(LOCAL_INTEGRATION_TESTS)<=len(rows)<=min(250,log["test_executions"])):
        return denied
    observed=set()
    for row in rows:
        if (type(row) is not dict or set(row)!={"id","status"} or row["status"]!="ok"
                or not isinstance(row["id"],str) or LOCAL_ID.fullmatch(row["id"]) is None
                or row["id"].rsplit(".",1)[0] not in LOCAL_TEST_PREFIXES
                or row["id"] in observed):
            return denied
        observed.add(row["id"])
    if not LOCAL_INTEGRATION_TESTS<=observed:
        return denied
    result=_gate("passed","reported_named_local_switch_checkpoint_tests",rid,jid)
    result["required_test_count"]=len(LOCAL_INTEGRATION_TESTS)
    result["named_test_executions"]=len(observed)
    result["regression_log_sha256"]=log["regression_log_sha256"]
    return result


def _local_learning(log,rid,jid):
    """Require a bounded fixture report and evidence the active model stayed put."""
    denied=_gate("blocked","local_learning_fixture_evidence_incomplete",rid,jid)
    fixture=log.get("fixture_learning")
    if (not _hex(log.get("regression_log_sha256"),DIGEST) or type(fixture) is not dict
            or set(fixture)!={"active_unchanged","baseline","candidate","holdout_rows","status","train_rows"}
            or fixture["active_unchanged"] is not True or fixture["status"]!="pending_human_review"
            or any(not _positive_int(fixture[k]) or fixture[k]>10000
                   for k in ("train_rows","holdout_rows"))):
        return denied
    for arm in ("baseline","candidate"):
        metrics=fixture[arm]
        if (type(metrics) is not dict or set(metrics)!={"macro_f1","negative_recall"}
                or any(type(v) not in (int,float) or not 0<=v<=1 for v in metrics.values())):
            return denied
    result=_gate("passed","reported_fixture_learning_active_unchanged_pending_human_review",rid,jid)
    result.update(fixture_only=True,train_rows=fixture["train_rows"],holdout_rows=fixture["holdout_rows"],
                  baseline=fixture["baseline"],candidate=fixture["candidate"],active_unchanged=True)
    return result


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
                if key=="rls":
                    gates["exact_scope_rls"]=dict(error)
                if key=="regression":
                    gates["local_integration_switch"]=dict(error)
                    gates["local_learning_fixture"]=dict(error)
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
            if capture.get("schema")==SCHEMA_V4 and ok:
                gates["local_integration_switch"]=_local_integration(log,rid,jid)
                gates["local_learning_fixture"]=_local_learning(log,rid,jid)
            else:
                reason="v4_named_fixture_evidence_required" if ok else "regression_evidence_incomplete"
                gates["local_integration_switch"]=_gate("blocked",reason,rid,jid)
                gates["local_learning_fixture"]=_gate("blocked",reason,rid,jid)
        elif key=="browser":
            ok=log.get("stage_h_viewports")==["1280x800","390x844"]
            gates[key]=_gate("passed" if ok else "blocked",
                             "reported_desktop_mobile_pass" if ok else "missing_viewport_log",rid,jid)
        elif key=="rls":
            ok=log.get("rls_lab_pass") is True
            gates[key]=_gate("passed" if ok else "blocked",
                             "reported_isolated_rls_pass" if ok else "missing_rls_log_marker",rid,jid)
            exact=(capture.get("schema") in (SCHEMA_V3,SCHEMA_V4) and ok
                   and log.get("exact_scope_rls_pass") is True
                   and log.get("rollback_completed") is True)
            gates["exact_scope_rls"]=_gate("passed" if exact else "blocked",
                             "reported_exact_scope_rls_and_rollback_pass" if exact else
                             "exact_scope_rls_and_rollback_evidence_required",rid,jid)
        else:
            static=(steps["Static code audit"]=="success" and
                    type(log.get("static_findings")) is int and log["static_findings"]==0)
            coverage=_complete_audit_coverage(log) if capture.get("schema") in (SCHEMA_V3,SCHEMA_V4) else None
            dep=(steps["Dependency vulnerability audit"]=="success" and coverage is not None
                 and log["dependency_findings"]==0)
            gates["static_analysis"]=_gate("passed" if static else "blocked",
                                        "reported_zero_static_findings" if static else "static_audit_not_clear",rid,jid)
            reason=("reported_zero_dependency_findings_with_complete_coverage" if dep else
                    "complete_audit_coverage_required" if coverage is None and
                    steps["Dependency vulnerability audit"]=="success" else "dependency_audit_not_clear")
            gates["dependency_audit"]=_gate("passed" if dep else "blocked",reason,rid,jid)
            gates["dependency_audit"]["coverage_verified"]=coverage is not None
            if coverage is not None:
                gates["dependency_audit"]["audited_packages"]=coverage["audited_packages"]
                gates["dependency_audit"]["dependency_findings"]=log["dependency_findings"]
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



def _urgency(claim,candidate,holdout):
    """Check aggregate arithmetic and scope. Never certify humans or model origin."""
    if claim is None:
        return _gate("blocked","no_independent_urgency_evidence")
    bad=_gate("blocked","unqualified_or_mismatched_urgency_metadata")
    if type(claim) is not dict:
        return bad
    digests=("manifest_sha256","gold_sha256","prediction_sha256","aggregate_sha256",
             "provenance_attestation_sha256")
    if (set(claim)!={"candidate","legacy_sha","kind","evidence_kind","origin","aggregate",*digests}
            or claim.get("candidate")!=candidate or claim.get("legacy_sha")!=LEGACY_MAIN
            or claim.get("kind")!="independent_individual_urgency_holdout"
            or not all(_hex(claim.get(k),DIGEST) for k in digests)
            or len({claim[k] for k in digests})!=len(digests)):
        return bad
    if claim["evidence_kind"]!="human_submission_unverified" or claim["origin"]!="external_capture_unverified":
        return _gate("blocked","urgency_fixture_or_wrong_capture_kind")
    if isinstance(holdout,dict) and {claim[k] for k in digests}&{
            holdout.get(k) for k in digests if isinstance(holdout.get(k),str)}:
        return _gate("blocked","semantic_and_urgency_artifacts_reused")
    report=claim["aggregate"]
    if (type(report) is not dict or set(report)!={
            "policy","status","cases","gold_labels","label_counts_by_domain","reviewer_exact_agreement",
            "composition_met","legacy_missing","legacy_warnings_suppressed","arms","diagnostic_floor_met",
            "independent_identity_verified","production_switch_authorized","semantic_pair_credit"}
            or capture_digest(report)!=claim["aggregate_sha256"]):
        return bad
    def counts(value,keys):
        return (type(value) is dict and set(value)<=keys and
                all(type(v) is int and v>=0 for v in value.values()))
    n=report.get("cases")
    labels=report.get("gold_labels")
    strata=report.get("label_counts_by_domain")
    if (report.get("policy")!=URGENCY_POLICY or not _positive_int(n) or n>MAX_CASES
            or not counts(labels,LABELS) or sum(labels.values())!=n
            or type(strata) is not dict or set(strata)!=DOMAINS
            or any(not counts(v,LABELS) for v in strata.values())
            or any(sum(v.get(k,0) for v in strata.values())!=labels.get(k,0) for k in LABELS)
            or report.get("independent_identity_verified") is not False
            or report.get("production_switch_authorized") is not False
            or type(report.get("semantic_pair_credit")) is not int or report["semantic_pair_credit"]!=0):
        return bad
    agree=report.get("reviewer_exact_agreement")
    if type(agree) not in (int,float) or not 0<=agree<=1 or abs(agree*n-round(agree*n))>1e-8:
        return bad
    composition=(n>=TOTAL_TARGET and all(labels.get(k,0)>=v for k,v in MIN_COUNTS.items())
                 and all(all(s.get(k,0)>=v for k,v in MIN_PER_DOMAIN.items()) for s in strata.values()))
    arms=report.get("arms")
    if type(arms) is not dict or set(arms)!={"legacy","text","parallel"}:
        return bad
    u,r,q=(labels.get(k,0) for k in ("urgent_review","routine_review","uncertain"))
    fields={"urgent","routine","uncertain","tp","urgent_missed","urgent_abstained","fp","tn",
            "routine_abstained","uncertain_flags","uncertain_abstained","uncertain_unflagged"}
    metric_fields={"precision","recall","recall_wilson_lower95","routine_flag_rate","definite_coverage"}
    for arm in arms.values():
        if (type(arm) is not dict or set(arm)!=fields|metric_fields
                or any(type(arm.get(k)) is not int or arm[k]<0 for k in fields)):
            return bad
        if (arm["urgent"]!=u or arm["routine"]!=r or arm["uncertain"]!=q
                or arm["tp"]+arm["urgent_missed"]!=u or arm["urgent_abstained"]>arm["urgent_missed"]
                or arm["fp"]+arm["tn"]+arm["routine_abstained"]!=r
                or arm["uncertain_flags"]+arm["uncertain_abstained"]+arm["uncertain_unflagged"]!=q):
            return bad
        tp,fp=arm["tp"],arm["fp"]
        metrics=dict(precision=tp/(tp+fp) if tp+fp else None,
                     recall=tp/u if u else None,recall_wilson_lower95=wilson_lower(tp,u),
                     routine_flag_rate=fp/r if r else None,
                     definite_coverage=(u+r-arm["urgent_abstained"]-arm["routine_abstained"])/(u+r)
                                       if u+r else None)
        if any((arm[k] is not None if v is None else
                type(arm[k]) not in (float,int) or abs(arm[k]-v)>1e-12)
               for k,v in metrics.items()):
            return bad
    old,new,parallel=(arms[k] for k in ("legacy","text","parallel"))
    missing=sum(old[k] for k in ("urgent_abstained","routine_abstained","uncertain_abstained"))
    if (type(report.get("legacy_missing")) is not int or report["legacy_missing"]!=missing
            or type(report.get("legacy_warnings_suppressed")) is not int
            or not 0<=report["legacy_warnings_suppressed"]<=old["tp"]+old["fp"]+old["uncertain_flags"]
            or any(new[k]!=0 for k in ("urgent_abstained","routine_abstained","uncertain_abstained"))
            or any(parallel[k]<max(old[k],new[k]) or parallel[k]>old[k]+new[k]
                   for k in ("tp","fp","uncertain_flags"))
            or any(parallel[k]>old[k] for k in ("urgent_abstained","routine_abstained","uncertain_abstained"))):
        return bad
    floor=(composition and missing==0 and report["legacy_warnings_suppressed"]==0
           and parallel["tp"]/u>=.95 and wilson_lower(parallel["tp"],u)>=.90
           and parallel["fp"]/r<=.20)
    expected=("diagnostic_floor_met_external_verification_required" if floor else "diagnostic_floor_not_met")
    if (report.get("composition_met") is not composition or report.get("diagnostic_floor_met") is not floor
            or report.get("status")!=expected):
        return bad
    if not floor:
        return _gate("blocked","urgency_diagnostic_threshold_not_met")
    return _gate("blocked","external_urgency_provenance_capture_and_acceptance_not_verified")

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
    fields={"schema","repository","branch","candidate","captured_at","runs","holdout"}
    if capture.get("schema") in (SCHEMA_V2,SCHEMA_V3,SCHEMA_V4):
        fields.add("urgency")
    if (set(capture)!=fields or capture["schema"] not in (SCHEMA,SCHEMA_V2,SCHEMA_V3,SCHEMA_V4)
            or capture["repository"]!=REPO or capture["branch"]!=BRANCH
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
    # Preserve historical v1-v3 technical semantics, not current integration
    # readiness. V4 requires explicit named executions and learning evidence.
    lab_keys={"local_integration_switch","local_learning_fixture"}
    lab_complete=all(gates[k]["status"]=="passed" for k in lab_keys)
    technical_complete=all(g["status"]=="passed" for k,g in gates.items()
                           if capture["schema"]==SCHEMA_V4 or k not in lab_keys)
    gates["independent_holdout"]=_holdout(capture["holdout"],candidate)
    gates["independent_urgency"]=_urgency(capture.get("urgency"),candidate,capture["holdout"])
    for gate,reason in (
        ("engine_contract_parity","actual_legacy_and_candidate_full_contract_and_rollback_not_verified"),
        ("institutional_authentication","external_identity_and_role_verification_pending"),
        ("operational_recovery","production_disaster_recovery_not_certified"),
        ("field_pilot","separate_field_authorization_and_actual_evidence_pending"),
        ("data_governance","rights_privacy_retention_and_key_controls_pending"),
        ("release_decision","separate_user_release_decision_required"),
    ):
        gates[gate]=_gate("blocked",reason)
    return dict(candidate=candidate,capture_sha256=pinned_digest,
                status="not_release_ready",technical_evidence_complete=technical_complete,
                local_lab_evidence_complete=lab_complete,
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
