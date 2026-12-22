"""Opt-in scoped case/source integration, in one synthetic SQLite database.

Caller supplies independently trusted latest heads and authenticated roles.
Historical states are not rewritten or automatically reopened.
"""
import sqlite3
import json
import hmac
import hashlib
from datetime import date,datetime,timezone
from contextlib import closing
from quality_lab.core_case_store import CaseStore,_checkpoint,MAX_EVENTS,empty_checkpoint,MAX_TICKET_BYTES
from quality_lab.core_source_store import SourceStore
from quality_lab.core_alert_review import review_escalation
from quality_lab.core_case_timeline import _token

MAX_INVENTORY=100


def _links(events):
    """Projection of original accepted events and append-only revalidations."""
    linked={i:e for i,e in enumerate(events,1) if e["event"] in ("detected","measured")}
    for event in events:
        if event["event"]=="evidence_revalidated":
            seq=event["target_seq"]
            if seq not in linked:
                raise ValueError("invalid revalidation target")
            linked[seq]=dict(linked[seq],provenance=event["replacement"])
    return list(linked.items())


class LinkedCaseStore:
    def __init__(self,path,case_key,source_key):
        if case_key==source_key:
            raise ValueError("separate case and source keys required")
        self.path=path
        self.cases=CaseStore(path,case_key)
        self.sources=SourceStore(path,source_key)

    @staticmethod
    def _receipt(registry,head,evidence_id,auth):
        return registry.receipt(evidence_id,checkpoint=head,**auth)

    @staticmethod
    def _link_issue(registry,head,event,auth):
        link=event.get("provenance")
        if not link:
            return "unlinked_evidence"
        if link["registry_id"]!=registry.registry_id:
            return "other_registry"
        prior=_checkpoint(tuple(link["registry_head"]))
        if prior[0]==0 or prior[0]>head[0] or registry._chain.entries[prior[0]-1]["mac"]!=prior[1]:
            return "registry_history_mismatch"
        try:
            receipt=LinkedCaseStore._receipt(registry,head,link["evidence_id"],auth)
        except ValueError as error:
            if str(error)=="unknown evidence":
                return "missing_evidence"
            raise
        if receipt["digest"]!=event.get("evidence_digest") or receipt["artifact_kind"]!="weekly_manifest":
            return "evidence_mismatch"
        if receipt["state"]!="corroborated":
            return receipt["state"]
        return None

    def apply_linked(self,scope,case_id,category,case_head,registry_id,registry_head,
                     operation,*args,evidence_id=None,tenant,roles,actor,now,categories=None):
        if operation not in ("open","measure","close"):
            raise ValueError("unsupported linked operation")
        case,case_head=self.cases._authorized_operation(scope,case_id,category,case_head,operation,
                                                            tenant,roles,actor,categories)
        registry=self.sources._registry(scope,registry_id,tenant,roles,actor,"analyst")
        registry_head=_checkpoint(registry_head)
        auth=dict(tenant=tenant,roles=roles,actor=actor)
        with closing(sqlite3.connect(self.path)) as db,db:
            # Verify both ledgers under the same local writer lock. No source
            # revocation can commit between this source check and case append.
            db.execute("BEGIN IMMEDIATE")
            self.cases._load(db,case,case_head)
            self.sources._load(db,registry,registry_head)
            source_events=registry._events(registry_head)
            if not isinstance(now,datetime) or now.utcoffset() is None:
                raise ValueError("aware linked time required")
            if source_events and datetime.fromisoformat(source_events[-1]["at"])>now.astimezone(timezone.utc):
                raise ValueError("linked decision predates registry evidence")
            events=case._events(case_head)
            if operation!="open":
                self.cases._require_not_disposed(events)
                if not events or not events[0].get("provenance"):
                    raise ValueError("case not opened with linked provenance")
                for _,event in _links(events):
                    issue=self._link_issue(registry,registry_head,event,auth)
                    if issue:
                        raise ValueError("prior evidence requires re-review: "+issue)
            head,entry=self.cases._transition(case,case_head,operation,args,tenant,roles,actor,now)
            event=entry["event"]
            if operation in ("open","measure"):
                if event["event"] not in ("detected","measured"):
                    # Blocked measurement is not a new accepted receipt.
                    raise ValueError("measurement unavailable for linked evidence")
                receipt=self._receipt(registry,registry_head,evidence_id,auth)
                if receipt["state"]!="corroborated" or receipt["artifact_kind"]!="weekly_manifest":
                    raise ValueError("active corroborated manifest required")
                if receipt["digest"]!=event.get("evidence_digest"):
                    raise ValueError("linked evidence digest mismatch")
                event=dict(event,provenance=dict(registry_id=registry_id,
                           registry_head=list(registry_head),evidence_id=evidence_id))
            else:
                if evidence_id is not None:
                    raise ValueError("closure rechecks existing links only")
                event=dict(event,provenance_checked=dict(registry_id=registry_id,registry_head=list(registry_head)))
            # Re-sign the single prospective event including validated link.
            case._chain.entries.pop()
            case._chain.append(event)
            head=case.checkpoint()
            case._events(head)
            self.cases._insert(db,case,case._chain.entries[-1])
        return head

    def re_review(self,scope,case_id,category,case_head,registry_id,registry_head,target_seq,
                  evidence_id,ledger,rows,decision_ref,*,tenant,roles,actor,now,categories=None):
        """Recompute the original period and append a separate reviewer decision.

        A corroborated replacement can restore a link only for the identical
        canonical projection and unchanged original counts. Changed data is
        recorded as a new-assessment requirement, never a rewrite.
        """
        case=self.cases._timeline(scope,case_id,category,categories,tenant,roles,actor,"case_evidence_reviewer")
        registry=self.sources._registry(scope,registry_id,tenant,roles,actor,"analyst")
        case_head=_checkpoint(case_head); registry_head=_checkpoint(registry_head)
        if type(target_seq) is not int or target_seq<1 or not _token(evidence_id) or not _token(decision_ref):
            raise ValueError("invalid re-review references")
        if not isinstance(now,datetime) or now.utcoffset() is None:
            raise ValueError("aware re-review time required")
        now=now.astimezone(timezone.utc)
        if case_head[0]>=MAX_EVENTS:
            raise ValueError("case event limit")
        auth=dict(tenant=tenant,roles=roles,actor=actor)
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("BEGIN IMMEDIATE")
            self.cases._load(db,case,case_head)
            self.sources._load(db,registry,registry_head)
            events=case._events(case_head)
            self.cases._require_not_disposed(events)
            source_events=registry._events(registry_head)
            if source_events and datetime.fromisoformat(source_events[-1]["at"])>now.astimezone(timezone.utc):
                raise ValueError("re-review predates registry evidence")
            target=dict(_links(events)).get(target_seq)
            if not target or not target.get("provenance"):
                raise ValueError("unknown linked measurement")
            issue=self._link_issue(registry,registry_head,target,auth)
            if issue not in ("revoked_source","withdrawn_evidence"):
                raise ValueError("only revoked or withdrawn evidence can be re-reviewed")
            old=target["provenance"]
            if evidence_id==old["evidence_id"]:
                raise ValueError("distinct replacement receipt required")
            receipt=self._receipt(registry,registry_head,evidence_id,auth)
            if receipt["state"]!="corroborated" or receipt["artifact_kind"]!="weekly_manifest":
                raise ValueError("active corroborated manifest required")
            old_evidence,old_review,_=registry._evidence(source_events,old["evidence_id"])
            new_evidence,new_review,_=registry._evidence(source_events,evidence_id)
            if old_evidence["source_id"]==new_evidence["source_id"]:
                raise ValueError("replacement must use a different source")
            source,origin,_=registry._source(source_events,new_evidence["source_id"])
            excluded={e["actor"] for e in events if e["event"] not in ("evidence_revalidated","evidence_revision_required")}
            old_source,old_origin,_=registry._source(source_events,old_evidence["source_id"])
            excluded.update(e["actor"] for e in (source,origin,new_evidence,new_review,old_source,old_origin,old_evidence,old_review) if e)
            if actor in excluded:
                raise PermissionError("separate case evidence reviewer required")
            end=date.fromisoformat(target["screening_end"] if target["event"]=="detected" else target["followup_end"])
            result=review_escalation(ledger,rows,scope,end,now.astimezone(timezone.utc).date(),
                                     tenant=tenant,roles=roles,categories=case.categories)
            if result["status"]!="review_only":
                raise ValueError("replacement measurement unavailable")
            if receipt["digest"]!=result["evidence_digest"]:
                raise ValueError("replacement evidence digest mismatch")
            chosen=next(x for x in result["category_results"] if x["category"]==category)
            c,n=chosen["current_records"],result["current_transactions"]
            if target["event"]=="detected":
                old_c,old_n=target["baseline_records"],target["baseline_transactions"]
                qualifies=category in result["review_candidates"]
            else:
                old_c,old_n=target["followup_records"],target["followup_transactions"]
                base=events[0]
                qualifies=(c*base["baseline_transactions"]<base["baseline_records"]*n
                           and c*target["previous_transactions"]<target["previous_records"]*n)
            original_qualifies=target["event"]=="detected" or target["state"]=="measured"
            same=(receipt["digest"]==target["evidence_digest"] and (c,n)==(old_c,old_n)
                  and qualifies==original_qualifies)
            replacement=dict(registry_id=registry_id,registry_head=list(registry_head),evidence_id=evidence_id)
            # Preserve historical state and original measurement. Changed data
            # gets a durable decision but does not unblock the old case.
            data=dict(target_seq=target_seq,prior_provenance=old,
                      replacement=replacement,previous_issue=issue,decision_ref=decision_ref,
                      recalculated_digest=result["evidence_digest"],recalculated_records=c,
                      recalculated_transactions=n,recalculated_rate=round(1000*c/n,2),
                      recalculated_qualifies=qualifies,
                      original_digest=target["evidence_digest"],original_records=old_c,
                      original_transactions=old_n,requires_new_assessment=not same)
            if "cycle" in events[-1]:
                data["cycle"]=events[-1]["cycle"]
            kind="evidence_revalidated" if same else "evidence_revision_required"
            head=case._append(events,now,actor,kind,events[-1]["state"],**data)
            case._events(head)
            self.cases._insert(db,case,case._chain.entries[-1])
        return dict(status="revalidated" if same else "new_assessment_required",checkpoint=head,
                    recalculated_rate=data["recalculated_rate"],recalculated_qualifies=qualifies,
                    historical_state=events[-1]["state"],auto_action=False)

    def approve_correction(self,scope,case_id,category,case_head,registry_id,registry_head,
                           revision_seq,ledger,rows,approval_ref,*,tenant,roles,actor,now,categories=None):
        """Approve a corrected historical assessment, not a case transition.

        Recompute the same period from supplied rows, require exact signed revision
        and current reviewed receipt, and record a second independent decision.
        Old evidence stays invalid: no automatic reopen/closure or new case.
        """
        case=self.cases._timeline(scope,case_id,category,categories,tenant,roles,actor,"case_correction_reviewer")
        registry=self.sources._registry(scope,registry_id,tenant,roles,actor,"analyst")
        case_head=_checkpoint(case_head); registry_head=_checkpoint(registry_head)
        if type(revision_seq) is not int or not 1<=revision_seq<=case_head[0] or not _token(approval_ref):
            raise ValueError("invalid correction references")
        if not isinstance(now,datetime) or now.utcoffset() is None:
            raise ValueError("aware correction time required")
        now=now.astimezone(timezone.utc)
        if case_head[0]>=MAX_EVENTS:
            raise ValueError("case event limit")
        auth=dict(tenant=tenant,roles=roles,actor=actor)
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("BEGIN IMMEDIATE")
            self.cases._load(db,case,case_head)
            self.sources._load(db,registry,registry_head)
            events=case._events(case_head)
            self.cases._require_not_disposed(events)
            source_events=registry._events(registry_head)
            if source_events and datetime.fromisoformat(source_events[-1]["at"])>now:
                raise ValueError("correction predates registry evidence")
            revision=events[revision_seq-1]
            if revision["event"]!="evidence_revision_required":
                raise ValueError("changed evidence revision required")
            target_seq=revision["target_seq"]
            if any(e.get("target_seq")==target_seq and e["event"] in
                   ("evidence_revalidated","evidence_revision_required","evidence_correction_approved")
                   for e in events[revision_seq:]):
                raise ValueError("revision already approved or superseded")
            target=dict(_links(events)).get(target_seq)
            if not target or target.get("provenance")!=revision["prior_provenance"]:
                raise ValueError("original evidence linkage changed")
            if self._link_issue(registry,registry_head,target,auth) not in ("revoked_source","withdrawn_evidence"):
                raise ValueError("original evidence not revoked or withdrawn")
            correction=dict(provenance=revision["replacement"],evidence_digest=revision["recalculated_digest"])
            if self._link_issue(registry,registry_head,correction,auth):
                raise ValueError("correction evidence no longer valid")
            excluded={e["actor"] for e in events if e["event"] not in
                      ("evidence_correction_approved","evidence_revalidated","evidence_revision_required")}
            excluded.add(revision["actor"])
            for link in (revision["prior_provenance"],revision["replacement"]):
                submitted,reviewed,_=registry._evidence(source_events,link["evidence_id"])
                source,origin,_=registry._source(source_events,submitted["source_id"])
                excluded.update(e["actor"] for e in (submitted,reviewed,source,origin) if e)
            if actor in excluded:
                raise PermissionError("independent correction reviewer required")
            end=date.fromisoformat(target["screening_end"] if target["event"]=="detected" else target["followup_end"])
            result=review_escalation(ledger,rows,scope,end,now.date(),tenant=tenant,roles=roles,categories=case.categories)
            if result["status"]!="review_only" or result["evidence_digest"]!=revision["recalculated_digest"]:
                raise ValueError("correction recomputation mismatch")
            chosen=next(x for x in result["category_results"] if x["category"]==category)
            c,n=chosen["current_records"],result["current_transactions"]
            if target["event"]=="detected":
                qualifies=category in result["review_candidates"]
            else:
                base=events[0]
                qualifies=(c*base["baseline_transactions"]<base["baseline_records"]*n
                           and c*target["previous_transactions"]<target["previous_records"]*n)
            if (c,n,qualifies)!=(revision["recalculated_records"],revision["recalculated_transactions"],
                                 revision["recalculated_qualifies"]):
                raise ValueError("correction calculation mismatch")
            data=dict(target_seq=target_seq,revision_seq=revision_seq,approval_ref=approval_ref,
                      correction_provenance=dict(revision["replacement"],registry_head=list(registry_head)),
                      corrected_digest=result["evidence_digest"],corrected_records=c,
                      corrected_transactions=n,corrected_rate=round(1000*c/n,2),
                      corrected_qualifies=qualifies,assessment_period_end=end.isoformat(),
                      historical_case_blocked=True,requires_new_case_review=True)
            if "cycle" in events[-1]:
                data["cycle"]=events[-1]["cycle"]
            head=case._append(events,now,actor,"evidence_correction_approved",events[-1]["state"],**data)
            case._events(head)
            self.cases._insert(db,case,case._chain.entries[-1])
        return dict(status="correction_approved",checkpoint=head,corrected_rate=data["corrected_rate"],
                    corrected_qualifies=qualifies,historical_case_blocked=True,
                    requires_new_case_review=True,historical_state=events[-1]["state"],auto_action=False)

    def dispose_corrected_detection(self,scope,case_id,category,case_head,registry_id,registry_head,
                                    approval_seq,ledger,rows,decision_ref,*,successor_id=None,
                                    tenant,roles,actor,now,categories=None):
        return self._disposition(scope,case_id,category,case_head,registry_id,registry_head,
                                 approval_seq,ledger,rows,decision_ref,successor_id=successor_id,
                                 tenant=tenant,roles=roles,actor=actor,now=now,categories=categories,prepare_only=False)

    def prepare_disposition(self,scope,case_id,category,case_head,registry_id,registry_head,
                            approval_seq,ledger,rows,decision_ref,*,successor_id=None,
                            tenant,roles,actor,now,categories=None):
        """Validate and sign both prospective events without writing either row."""
        return self._disposition(scope,case_id,category,case_head,registry_id,registry_head,
                                 approval_seq,ledger,rows,decision_ref,successor_id=successor_id,
                                 tenant=tenant,roles=roles,actor=actor,now=now,categories=categories,prepare_only=True)

    def _disposition(self,scope,case_id,category,case_head,registry_id,registry_head,
                     approval_seq,ledger,rows,decision_ref,*,successor_id,
                     tenant,roles,actor,now,categories,prepare_only):
        """Explicit disposition of one corrected detection; atomic successor if warranted.

        Historical period only, no automatic alert, closure or follow-up inference.
        A disposed case remains read-only. A later source revocation flags the
        decision; it does not reopen or create another historical case.
        """
        case=self.cases._timeline(scope,case_id,category,categories,tenant,roles,actor,"case_disposition_reviewer")
        registry=self.sources._registry(scope,registry_id,tenant,roles,actor,"analyst")
        case_head=_checkpoint(case_head); registry_head=_checkpoint(registry_head)
        if type(approval_seq) is not int or not 1<=approval_seq<=case_head[0] or not _token(decision_ref):
            raise ValueError("invalid disposition references")
        if successor_id is not None and (not _token(successor_id) or successor_id==case_id):
            raise ValueError("distinct successor case required")
        if not isinstance(now,datetime) or now.utcoffset() is None:
            raise ValueError("aware disposition time required")
        now=now.astimezone(timezone.utc)
        if case_head[0]>=MAX_EVENTS:
            raise ValueError("case event limit")
        auth=dict(tenant=tenant,roles=roles,actor=actor)
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("BEGIN IMMEDIATE")
            self.cases._load(db,case,case_head)
            self.sources._load(db,registry,registry_head)
            events=case._events(case_head)
            self.cases._require_not_disposed(events)
            source_events=registry._events(registry_head)
            if source_events and datetime.fromisoformat(source_events[-1]["at"])>now:
                raise ValueError("disposition predates registry evidence")
            approval=events[approval_seq-1]
            if approval["event"]!="evidence_correction_approved" or approval["target_seq"]!=1:
                raise ValueError("approved corrected detection required")
            if any(e.get("target_seq")==1 and e["event"] in
                   ("evidence_revalidated","evidence_revision_required","evidence_correction_approved")
                   for e in events[approval_seq:]):
                raise ValueError("correction approval superseded")
            # Do not supersede a case with outstanding follow-up measurements:
            # correcting a baseline cannot reconstruct action history.
            if any(e["event"] in ("implemented","measured","closed") for e in events):
                raise ValueError("historical action case requires separate disposition policy")
            target=dict(_links(events))[1]
            if self._link_issue(registry,registry_head,target,auth) not in ("revoked_source","withdrawn_evidence"):
                raise ValueError("original detection evidence not revoked or withdrawn")
            corrected=dict(provenance=approval["correction_provenance"],evidence_digest=approval["corrected_digest"])
            if self._link_issue(registry,registry_head,corrected,auth):
                raise ValueError("approved correction evidence no longer valid")
            excluded={e["actor"] for e in events}
            # Assignment owner is also excluded even before implementation.
            excluded.update(e["owner"] for e in events if e["event"]=="assigned" and "owner" in e)
            for link in (target["provenance"],approval["correction_provenance"]):
                submitted,reviewed,_=registry._evidence(source_events,link["evidence_id"])
                source,origin,_=registry._source(source_events,submitted["source_id"])
                excluded.update(e["actor"] for e in (submitted,reviewed,source,origin) if e)
            if actor in excluded:
                raise PermissionError("independent disposition reviewer required")
            end=date.fromisoformat(approval["assessment_period_end"])
            result=review_escalation(ledger,rows,scope,end,now.date(),tenant=tenant,roles=roles,categories=case.categories)
            if result["status"]!="review_only" or result["evidence_digest"]!=approval["corrected_digest"]:
                raise ValueError("disposition recomputation mismatch")
            chosen=next(x for x in result["category_results"] if x["category"]==category)
            c,n=chosen["current_records"],result["current_transactions"]
            qualifies=category in result["review_candidates"]
            if (c,n,qualifies)!=(approval["corrected_records"],approval["corrected_transactions"],approval["corrected_qualifies"]):
                raise ValueError("disposition calculation mismatch")
            if qualifies!=(successor_id is not None):
                raise ValueError("successor required only for qualifying correction")
            approval_head=[approval_seq,case._chain.entries[approval_seq-1]["mac"]]
            checked_link=dict(approval["correction_provenance"],registry_head=list(registry_head))
            successor_head=None
            successor_entry=None
            if qualifies:
                child=self.cases._timeline(scope,successor_id,category,categories,tenant,roles,actor,"analyst")
                self.cases._load(db,child,empty_checkpoint())
                _,entry=self.cases._transition(child,empty_checkpoint(),"open",(ledger,rows,end),tenant,roles,actor,now)
                event=entry["event"]
                if event["evidence_digest"]!=approval["corrected_digest"]:
                    raise ValueError("successor evidence mismatch")
                event=dict(event,provenance=checked_link,supersedes=dict(case_id=case_id,approval_head=approval_head))
                child._chain.entries.pop()
                child._chain.append(event)
                successor_head=child.checkpoint()
                child._events(successor_head)
                successor_entry=child._chain.entries[-1]
                if not prepare_only:
                    self.cases._insert(db,child,successor_entry)
            decision="successor_opened" if qualifies else "corrected_screen_not_qualifying"
            data=dict(target_seq=1,approval_head=approval_head,decision_ref=decision_ref,
                      disposition=decision,successor_case_id=successor_id,
                      successor_opening_head=list(successor_head) if successor_head else None,
                      correction_provenance=checked_link,corrected_digest=approval["corrected_digest"],
                      corrected_rate=approval["corrected_rate"],historical_case_frozen=True)
            if "cycle" in events[-1]:
                data["cycle"]=events[-1]["cycle"]
            head=case._append(events,now,actor,"corrected_detection_disposed",events[-1]["state"],**data)
            case._events(head)
            if prepare_only:
                body=dict(schema="linked-disposition-prepared-v1",scope=list(self.cases._identity(case)),
                          category=category,taxonomy=sorted(case.categories),registry_id=registry_id,
                          registry_head=list(registry_head),parent_base=list(case_head),parent_next=list(head),
                          parent_entry=case._chain.entries[-1],successor_id=successor_id,
                          successor_next=list(successor_head) if successor_head else None,successor_entry=successor_entry)
                ticket=dict(body=body,mac=self._disposition_ticket_mac(body))
                if len(json.dumps(ticket,ensure_ascii=False,allow_nan=False).encode("utf-8"))>MAX_TICKET_BYTES:
                    raise ValueError("disposition recovery ticket too large")
                return ticket
            self.cases._insert(db,case,case._chain.entries[-1])
        return dict(status=decision,checkpoint=head,successor_checkpoint=successor_head,
                    successor_case_id=successor_id,historical_state=events[-1]["state"],
                    historical_case_frozen=True,auto_action=False)

    def _disposition_ticket_mac(self,body):
        payload=json.dumps(body,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode("utf-8")
        return hmac.new(self.cases._key,b"estibaq-linked-disposition-prepared-v1\x00"+payload,hashlib.sha256).hexdigest()

    def recover_disposition(self,scope,case_id,category,case_head,registry_id,registry_head,ticket,*,
                            successor_id=None,tenant,roles,actor,categories=None):
        """Apply both exact prepared events or confirm both exact committed events.

        Caller must durably retain the ticket and trusted original parent/source
        checkpoints before any attempt. No discovery/adoption of database heads.
        A changed source head blocks first application; after a confirmed earlier
        commit, current source validity is reported separately without rewriting.
        """
        case=self.cases._timeline(scope,case_id,category,categories,tenant,roles,actor,"case_recovery")
        registry=self.sources._registry(scope,registry_id,tenant,roles,actor,"analyst")
        case_head=_checkpoint(case_head); registry_head=_checkpoint(registry_head)
        if successor_id is not None and (not _token(successor_id) or successor_id==case_id):
            raise ValueError("invalid recovery successor")
        child=self.cases._timeline(scope,successor_id,category,categories,tenant,roles,actor,"case_recovery") if successor_id else None
        if not isinstance(ticket,dict) or set(ticket)!={"body","mac"} or not isinstance(ticket["body"],dict):
            raise ValueError("invalid disposition recovery ticket")
        try:
            raw=json.dumps(ticket,ensure_ascii=False,allow_nan=False).encode("utf-8")
            if len(raw)>MAX_TICKET_BYTES:
                raise ValueError("disposition recovery ticket too large")
            ticket=json.loads(raw)
            body=ticket["body"]
            valid=(isinstance(ticket["mac"],str) and hmac.compare_digest(ticket["mac"],self._disposition_ticket_mac(body))
                   and body["schema"]=="linked-disposition-prepared-v1"
                   and body["scope"]==list(self.cases._identity(case)) and body["category"]==category
                   and body["taxonomy"]==sorted(case.categories) and body["registry_id"]==registry_id
                   and _checkpoint(tuple(body["parent_base"]))==case_head and body["successor_id"]==successor_id)
            prepared_registry=_checkpoint(tuple(body["registry_head"]))
            parent_next=_checkpoint(tuple(body["parent_next"]))
            parent_entry=body["parent_entry"]; parent_event=parent_entry["event"]
            link=parent_event["correction_provenance"]
            valid=valid and parent_next[0]==case_head[0]+1 and parent_entry["seq"]==parent_next[0] and parent_entry["mac"]==parent_next[1]
            valid=valid and parent_event["event"]=="corrected_detection_disposed" and parent_event["target_seq"]==1
            valid=valid and parent_event["successor_case_id"]==successor_id and link["registry_id"]==registry_id
            valid=valid and tuple(link["registry_head"])==prepared_registry
            child_entry=body["successor_entry"]
            child_next=_checkpoint(tuple(body["successor_next"])) if child else None
            if child:
                ce=child_entry["event"]
                valid=(valid and child_next[0]==1 and child_entry["seq"]==1 and child_entry["mac"]==child_next[1]
                       and parent_event["disposition"]=="successor_opened"
                       and parent_event["successor_opening_head"]==list(child_next)
                       and ce["event"]=="detected" and ce["provenance"]==link
                       and ce["evidence_digest"]==parent_event["corrected_digest"]
                       and ce["supersedes"]==dict(case_id=case_id,approval_head=parent_event["approval_head"]))
            else:
                valid=valid and child_entry is None and body["successor_next"] is None
                valid=valid and parent_event["successor_opening_head"] is None and parent_event["disposition"]=="corrected_screen_not_qualifying"
        except (TypeError,ValueError,KeyError,RecursionError,OverflowError,AttributeError) as error:
            raise ValueError("invalid disposition recovery ticket") from error
        if not valid:
            raise ValueError("invalid disposition recovery ticket")
        auth=dict(tenant=tenant,roles=roles,actor=actor)
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("BEGIN IMMEDIATE")
            self.sources._load(db,registry,registry_head)
            # The signed preparation registry head must be an ancestor of the
            # independently supplied current registry head.
            if (prepared_registry[0]==0 or prepared_registry[0]>registry_head[0] or
                registry._chain.entries[prepared_registry[0]-1]["mac"]!=prepared_registry[1]):
                raise ValueError("disposition recovery registry history diverged")
            self.cases._read(db,case)
            if child:
                self.cases._read(db,child)
            parent_count=len(case._chain.entries)
            child_count=len(child._chain.entries) if child else 0
            issue=self._link_issue(registry,registry_head,dict(provenance=link,evidence_digest=parent_event["corrected_digest"]),auth)
            if parent_count==case_head[0] and child_count==0:
                events=case._events(case_head)
                self.cases._require_not_disposed(events)
                if registry_head!=prepared_registry or issue:
                    raise ValueError("disposition recovery source head changed")
                if child:
                    child._events(empty_checkpoint())
                    child._chain.entries.append(child_entry)
                    child._events(child_next)
                case._chain.entries.append(parent_entry)
                case._events(parent_next)
                if child:
                    self.cases._insert(db,child,child_entry)
                self.cases._insert(db,case,parent_entry)
                status="applied"
            elif parent_count==parent_next[0] and child_count==(1 if child else 0):
                case._events(parent_next)
                if case._chain.entries[-1]!=parent_entry:
                    raise ValueError("disposition recovery parent entry mismatch")
                if child:
                    child._events(child_next)
                    if child._chain.entries[0]!=child_entry:
                        raise ValueError("disposition recovery successor entry mismatch")
                status="already_committed"
            else:
                raise ValueError("disposition recovery heads diverged")
        return dict(status=status,checkpoint=parent_next,successor_checkpoint=child_next,
                    successor_case_id=successor_id,evidence_current=issue is None,evidence_issue=issue,
                    auto_action=False)

    def impact(self,scope,registry_id,registry_head,inventory,*,tenant,roles,actor):
        """Read-only queue from caller's trusted scoped inventory, not DB discovery.

        Inventory: {case_id: (category, trusted_head, taxonomy_or_None)}.
        Covers only supplied cases; cannot prove inventory completeness.
        """
        registry=self.sources._registry(scope,registry_id,tenant,roles,actor,"analyst")
        registry_head=_checkpoint(registry_head)
        if not isinstance(inventory,dict) or len(inventory)>MAX_INVENTORY:
            raise ValueError("invalid case inventory")
        auth=dict(tenant=tenant,roles=roles,actor=actor)
        result=[]
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN")
            self.sources._load(db,registry,registry_head)
            for case_id,(category,head,categories) in sorted(inventory.items()):
                case=self.cases._timeline(scope,case_id,category,categories,tenant,roles,actor,"analyst")
                self.cases._load(db,case,_checkpoint(head))
                events=case._events(head)
                links=_links(events)
                issues=[dict(seq=seq,cycle=e.get("cycle",0),reason=issue)
                        for seq,e in links if (issue:=self._link_issue(registry,registry_head,e,auth))]
                # A correction is a separate, time-sensitive assessment. It
                # never removes the historical block or replaces past metrics.
                revisions={}
                for i,e in enumerate(events,1):
                    if e["event"]=="evidence_revision_required":
                        revisions[e["target_seq"]]=(i,e,None)
                    elif e["event"]=="evidence_revalidated":
                        revisions.pop(e["target_seq"],None)
                    elif e["event"]=="evidence_correction_approved":
                        seq=e["target_seq"]
                        if seq not in revisions or revisions[seq][0]!=e["revision_seq"]:
                            raise ValueError("correction history mismatch")
                        j,revision,_=revisions[seq]
                        revisions[seq]=(j,revision,e)
                corrections=[]
                for seq,(j,revision,approved) in sorted(revisions.items()):
                    effective=dict(provenance=(approved["correction_provenance"] if approved else revision["replacement"]),
                                   evidence_digest=revision["recalculated_digest"])
                    issue=self._link_issue(registry,registry_head,effective,auth)
                    corrections.append(dict(target_seq=seq,revision_seq=j,corrected_rate=revision["recalculated_rate"],
                        corrected_qualifies=revision["recalculated_qualifies"],
                        status="correction_evidence_invalid" if issue else "correction_approved" if approved else "awaiting_correction_approval",
                        issue=issue,historical_case_blocked=True,requires_new_case_review=True))
                dispositions=[]
                for e in events:
                    if e["event"]!="corrected_detection_disposed":
                        continue
                    issue=self._link_issue(registry,registry_head,dict(provenance=e["correction_provenance"],
                                                                     evidence_digest=e["corrected_digest"]),auth)
                    sid=e["successor_case_id"]
                    link_status="not_applicable" if sid is None else "not_in_inventory"
                    if sid is not None and sid in inventory:
                        child_category,child_head,child_taxonomy=inventory[sid]
                        child=self.cases._timeline(scope,sid,child_category,child_taxonomy,tenant,roles,actor,"analyst")
                        child_head=_checkpoint(child_head)
                        self.cases._load(db,child,child_head)
                        child_events=child._events(child_head)
                        if (not child_events or child_category!=category or child_events[0].get("supersedes")!=
                            dict(case_id=case_id,approval_head=e["approval_head"]) or
                            [1,child._chain.entries[0]["mac"]]!=e["successor_opening_head"]):
                            raise ValueError("successor lineage mismatch")
                        link_status="verified_opening_link"
                    dispositions.append(dict(decision=e["disposition"],corrected_rate=e["corrected_rate"],
                        successor_case_id=sid,link_status=link_status,status="disposition_evidence_invalid" if issue else "recorded",
                        issue=issue,historical_case_frozen=True))
                if dispositions:
                    for correction in corrections:
                        if correction["target_seq"]==1:
                            correction["requires_new_case_review"]=dispositions[-1]["status"]!="recorded"
                state=events[-1]["state"] if events else "not_opened"
                result.append(dict(case_id=case_id,state=state,evidence_events=len(links),linked_events=sum(bool(e.get("provenance")) for _,e in links),
                                   status="requires_re_review" if issues else "current" if links else "not_opened",
                                   issues=issues,re_review_decisions=[dict(seq=e["target_seq"],decision=e["event"],
                                       recalculated_rate=e["recalculated_rate"],requires_new_assessment=e["requires_new_assessment"])
                                       for e in events if e["event"] in ("evidence_revalidated","evidence_revision_required")],
                                   corrected_assessments=corrections,dispositions=dispositions,
                                   supersedes=events[0].get("supersedes") if events else None,
                                   auto_reopened=False,auto_action=False))
        return dict(synthetic=True,inspected=len(result),requires_re_review=sum(x["status"]=="requires_re_review" for x in result),
                    correction_approved_cases=sum(any(c["status"]=="correction_approved" for c in x["corrected_assessments"]) for x in result),
                    corrections_pending=sum(c["status"]!="correction_approved" for x in result for c in x["corrected_assessments"]),
                    disposed_cases=sum(bool(x['dispositions']) for x in result),
                    cases=result,inventory_complete=False,auto_action=False)
