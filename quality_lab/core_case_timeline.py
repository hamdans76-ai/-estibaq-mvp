"""Synthetic one-case lifecycle, with existing HMAC audit chain and trusted checkpoint.

Caller authenticates tenant and role/actor tokens. No production storage or actions.
An observed rate decrease is not proof of causality or resolution.
"""
from datetime import date, datetime, timedelta, timezone
from quality_lab.core_audit_chain import AuditChain
from quality_lab.core_alert_review import review_escalation
from quality_lab.service_quality import Scope

CATEGORY_LIMIT=200
MAX_CYCLES=5  # laboratory bound; not an operational or calibrated policy


def _token(v):
    return isinstance(v,str) and 0<len(v)<=CATEGORY_LIMIT and v==v.strip()


def _utc(now):
    if not isinstance(now,datetime) or now.utcoffset() is None:
        raise ValueError("aware time required")
    return now.astimezone(timezone.utc)


def _stamp(value):
    return datetime.fromisoformat(value)


class CaseTimeline:
    """One authorized scope, one category, one candidate. Caller holds trusted checkpoint."""
    def __init__(self, scope, case_id, category, key, *, categories=None):
        if (not isinstance(scope,Scope) or not all(_token(v) for v in
                (scope.tenant,scope.service,scope.channel,case_id,category))):
            raise ValueError("invalid case scope")
        if categories is None:
            categories={category}
        if (not isinstance(categories,(set,frozenset)) or category not in categories
                or not all(_token(c) for c in categories)):
            raise ValueError("invalid case taxonomy")
        self.categories=frozenset(categories)
        self.scope=scope
        self.case_id=case_id
        self.category=category
        self._chain=AuditChain(key)

    def checkpoint(self):
        return self._chain.checkpoint()

    def _auth(self,tenant,roles,actor,role):
        if (tenant!=self.scope.tenant or not isinstance(roles,(set,frozenset))
                or role not in roles or not _token(actor)):
            raise PermissionError("case role/scope denied")

    def _events(self,checkpoint):
        if not self._chain.verify(checkpoint):
            raise ValueError("case checkpoint mismatch")
        events=[entry["event"] for entry in self._chain.entries]
        if any(e.get("case_id")!=self.case_id or e.get("category")!=self.category
                or e.get("scope")!=[self.scope.tenant,self.scope.service,self.scope.channel]
                or e.get("taxonomy")!=sorted(self.categories)
                or e.get("synthetic") is not True for e in events):
            raise ValueError("case chain context mismatch")
        return events

    def _append(self,events,timestamp,actor,kind,state,**data):
        # Only actor tokens and compact aggregate evidence are recorded, never text.
        if events and timestamp<_stamp(events[-1]["at"]):
            raise ValueError("non-monotonic case time")
        self._chain.append(dict(case_id=self.case_id,category=self.category,
            scope=[self.scope.tenant,self.scope.service,self.scope.channel],
            taxonomy=sorted(self.categories),at=timestamp.isoformat(),actor=actor,event=kind,state=state,synthetic=True,**data))
        return self._chain.checkpoint()

    @staticmethod
    def _last(events,expected,now):
        if not events or events[-1]["state"]!=expected:
            raise ValueError("invalid case transition")
        if now<_stamp(events[-1]["at"]):
            raise ValueError("non-monotonic case time")
        return events[-1]

    def open(self,ledger,rows,end,*,tenant,roles,actor,now,checkpoint):
        self._auth(tenant,roles,actor,"analyst")
        events=self._events(checkpoint); now=_utc(now)
        if events:
            raise ValueError("case already exists")
        if type(end) is not date or end>now.date():
            raise ValueError("screening period not completed")
        result=review_escalation(ledger,rows,self.scope,end,now.date(),
            tenant=tenant,roles=roles,categories=self.categories)
        if result["status"]!="review_only" or self.category not in result["review_candidates"]:
            raise ValueError("no evidence-linked review candidate")
        chosen=next(r for r in result["category_results"] if r["category"]==self.category)
        return self._append(events,now,actor,"detected","detected",
            screening_end=end.isoformat(),screening_policy=result["policy"],
            evidence_schema=result["evidence_schema"],evidence_digest=result["evidence_digest"],
            baseline_records=chosen["current_records"],baseline_transactions=result["current_transactions"])

    def acknowledge(self,*,tenant,roles,actor,now,checkpoint):
        self._auth(tenant,roles,actor,"analyst")
        events=self._events(checkpoint); now=_utc(now)
        self._last(events,"detected",now)
        return self._append(events,now,actor,"acknowledged","acknowledged")

    def assign(self,owner,action_code,*,tenant,roles,actor,now,checkpoint):
        self._auth(tenant,roles,actor,"analyst")
        events=self._events(checkpoint); now=_utc(now)
        self._last(events,"acknowledged",now)
        if not _token(owner) or not _token(action_code) or owner==actor:
            raise ValueError("distinct owner and action reference required")
        return self._append(events,now,actor,"assigned","assigned",owner=owner,action_code=action_code,cycle=1)

    def reassign(self,owner,action_code,reason_ref,*,tenant,roles,actor,now,checkpoint):
        """Start a distinct corrective cycle only after verified non-closure."""
        self._auth(tenant,roles,actor,"analyst")
        events=self._events(checkpoint); now=_utc(now)
        previous=self._last(events,"needs_followup",now)
        if previous["cycle"]>=MAX_CYCLES:
            raise ValueError("cycle limit reached; separate review required")
        if not all(_token(v) for v in (owner,action_code,reason_ref)) or owner==actor:
            raise ValueError("distinct owner and action/revision references required")
        if any(e["event"]=="assigned" and e["action_code"]==action_code for e in events):
            raise ValueError("action reference already used")
        if any(e["event"] in ("measured","measurement_blocked") and e["actor"]==owner for e in events):
            raise PermissionError("prior verifier cannot become an implementing owner")
        return self._append(events,now,actor,"assigned","assigned",owner=owner,
                            action_code=action_code,reason_ref=reason_ref,cycle=previous["cycle"]+1)

    def implement(self,implementation_ref,*,tenant,roles,actor,now,checkpoint):
        self._auth(tenant,roles,actor,"case_owner")
        events=self._events(checkpoint); now=_utc(now)
        assigned=self._last(events,"assigned",now)
        if assigned["owner"]!=actor:
            raise PermissionError("assigned owner required")
        if not _token(implementation_ref):
            raise ValueError("implementation evidence reference required")
        if any(e["event"]=="implemented" and e["implementation_ref"]==implementation_ref for e in events):
            raise ValueError("implementation reference already used")
        return self._append(events,now,actor,"implemented","implemented",
                            implementation_ref=implementation_ref,cycle=assigned["cycle"])

    def measure(self,ledger,rows,*,tenant,roles,actor,now,checkpoint):
        self._auth(tenant,roles,actor,"case_verifier")
        if "analyst" not in roles:
            raise PermissionError("measurement analyst required")
        events=self._events(checkpoint); now=_utc(now)
        self._last(events,"implemented",now)
        implemented=next(e for e in reversed(events) if e["event"]=="implemented")
        if any(e["event"]=="implemented" and e["actor"]==actor for e in events):
            raise PermissionError("owner cannot verify own implementation")
        first_day=_stamp(implemented["at"]).date()+timedelta(days=1)
        end=first_day+timedelta(days=7)
        if now.date()<end:
            raise ValueError("seven completed post-implementation UTC days required")
        # Existing screening also requires a complete preceding week; compare only
        # its final week with the original detection week and prior measured cycle.
        result=review_escalation(ledger,rows,self.scope,end,now.date(),
            tenant=tenant,roles=roles,categories=self.categories)
        if result["status"]!="review_only":
            return self._append(events,now,actor,"measurement_blocked","implemented",
                reason=result["blocked_reason"],followup_start=first_day.isoformat(),followup_end=end.isoformat(),
                cycle=implemented["cycle"])
        selected=next(r for r in result["category_results"] if r["category"]==self.category)
        before=events[0]
        c1,n1=before["baseline_records"],before["baseline_transactions"]
        c2,n2=selected["current_records"],result["current_transactions"]
        previous=next((e for e in reversed(events) if e["event"]=="measured"),None)
        p,n=(previous["followup_records"],previous["followup_transactions"]) if previous else (c1,n1)
        if previous and first_day<_stamp(previous["followup_end"]).date():
            raise ValueError("post-action windows must not overlap")
        diff=c2*n1-c1*n2
        step_diff=c2*n-p*n2
        outcome="observed_decrease" if diff<0 else "observed_increase" if diff>0 else "unchanged"
        step_outcome="observed_decrease" if step_diff<0 else "observed_increase" if step_diff>0 else "unchanged"
        return self._append(events,now,actor,"measured","measured" if diff<0 and step_diff<0 else "needs_followup",
             cycle=implemented["cycle"],followup_start=first_day.isoformat(),followup_end=end.isoformat(),
             evidence_schema=result["evidence_schema"],evidence_digest=result["evidence_digest"],
             followup_transactions=n2,followup_records=c2,
             previous_records=p,previous_transactions=n,previous_rate=round(1000*p/n,2),
             baseline_rate=round(1000*c1/n1,2),followup_rate=round(1000*c2/n2,2),
             delta_per_1000=round(1000*diff/(n1*n2),2),
             step_delta_per_1000=round(1000*step_diff/(n*n2),2),
             outcome=outcome,step_outcome=step_outcome,causality_established=False)

    def close(self,decision_ref,*,tenant,roles,actor,now,checkpoint):
        self._auth(tenant,roles,actor,"case_reviewer")
        events=self._events(checkpoint); now=_utc(now)
        measured=self._last(events,"measured",now)
        if any(e["event"] in ("implemented","measured","measurement_blocked") and e["actor"]==actor for e in events):
            raise PermissionError("separate closure reviewer required")
        if not _token(decision_ref):
            raise ValueError("closure review reference required")
        return self._append(events,now,actor,"closed","reviewed_closed",
                            decision_ref=decision_ref,cycle=measured["cycle"],causality_established=False)

    def summary(self,*,tenant,roles,actor,checkpoint):
        self._auth(tenant,roles,actor,"analyst")
        events=self._events(checkpoint)
        result=dict(synthetic=True,case_id=self.case_id,category=self.category,
            state=events[-1]["state"] if events else "not_opened",
            response_hours=None,assignment_to_implementation_hours=None,
            detection_to_closure_hours=None,outcome=None,baseline_rate=None,
            followup_rate=None,delta_per_1000=None,baseline_records=None,baseline_transactions=None,
            followup_records=None,followup_transactions=None,causality_established=False,
            auto_action=False,cycles=[],completed_cycles=0,retry_available=False,cycle_limit=MAX_CYCLES,
            step_delta_per_1000=None,step_outcome=None,latest_measurement_cycle=None,baseline_evidence_digest=None,stage_log=[{"event":e["event"],"at":e["at"]} for e in events])
        if not events:
            return result
        by_kind={e["event"]:e for e in events}
        def hours(a,b):
            return round((_stamp(by_kind[b]["at"])-_stamp(by_kind[a]["at"])).total_seconds()/3600,2) if a in by_kind and b in by_kind else None
        result.update(response_hours=hours("detected","acknowledged"),
            detection_to_closure_hours=hours("detected","closed"))
        opened=events[0]
        result.update(baseline_records=opened["baseline_records"],baseline_transactions=opened["baseline_transactions"])
        result["baseline_evidence_digest"]=opened.get("evidence_digest")
        result["baseline_rate"]=round(1000*opened["baseline_records"]/opened["baseline_transactions"],2)
        if "measured" in by_kind:
            result["latest_measurement_cycle"]=by_kind["measured"]["cycle"]
            result.update({k:by_kind["measured"][k] for k in ("outcome","followup_rate","delta_per_1000","followup_records","followup_transactions","step_delta_per_1000","step_outcome")})
        for assignment in (e for e in events if e["event"]=="assigned"):
            cycle=assignment["cycle"]
            history=[e for e in events if e.get("cycle")==cycle]
            executed=next((e for e in history if e["event"]=="implemented"),None)
            measured=next((e for e in history if e["event"]=="measured"),None)
            item=dict(cycle=cycle,state=history[-1]["state"],
                      implementation_hours=round((_stamp(executed["at"])-_stamp(assignment["at"])).total_seconds()/3600,2) if executed else None,
                      blocked_measurements=sum(e["event"]=="measurement_blocked" for e in history))
            if measured:
                item.update({k:measured[k] for k in (
                    "followup_start","followup_end","previous_records","previous_transactions","previous_rate",
                    "followup_records","followup_transactions","followup_rate","baseline_rate",
                    "delta_per_1000","step_delta_per_1000","outcome","step_outcome")})
            if measured:
                item["evidence_digest"]=measured.get("evidence_digest")
            result["cycles"].append(item)
        if result["cycles"]:
            result["assignment_to_implementation_hours"]=result["cycles"][-1]["implementation_hours"]
        result["completed_cycles"]=sum("followup_rate" in c for c in result["cycles"])
        result["retry_available"]=result["state"]=="needs_followup" and len(result["cycles"])<MAX_CYCLES
        return result
