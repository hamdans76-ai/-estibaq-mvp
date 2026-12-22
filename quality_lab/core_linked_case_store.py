"""Opt-in scoped case/source integration, in one synthetic SQLite database.

Caller supplies independently trusted latest heads and authenticated roles.
Historical states are not rewritten or automatically reopened.
"""
import sqlite3
from datetime import datetime,timezone
from contextlib import closing
from quality_lab.core_case_store import CaseStore,_checkpoint
from quality_lab.core_source_store import SourceStore

MAX_INVENTORY=100


def _links(events):
    return [(i,e) for i,e in enumerate(events,1) if e["event"] in ("detected","measured")]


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
                state=events[-1]["state"] if events else "not_opened"
                result.append(dict(case_id=case_id,state=state,evidence_events=len(links),linked_events=sum(bool(e.get("provenance")) for _,e in links),
                                   status="requires_re_review" if issues else "current" if links else "not_opened",
                                   issues=issues,auto_reopened=False,auto_action=False))
        return dict(synthetic=True,inspected=len(result),requires_re_review=sum(x["status"]=="requires_re_review" for x in result),
                    cases=result,inventory_complete=False,auto_action=False)
