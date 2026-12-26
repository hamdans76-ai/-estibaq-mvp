"""Synthetic historical risk ledger. No automatic closure or production access."""
import sqlite3
from quality_lab.core_audit_store import AuditStore

class RiskMemory(AuditStore):
    def __init__(self,path,key,tenant):
        if not isinstance(tenant,str) or not tenant.strip():
            raise ValueError("tenant required")
        self.tenant=tenant
        super().__init__(path,key)

    def _events(self,chain,checkpoint):
        if not chain.verify(checkpoint):
            raise ValueError("checkpoint mismatch")
        records={}
        for entry in chain.entries:
            e=entry["event"]
            if e.get("tenant")!=self.tenant or e.get("synthetic") is not True:
                raise PermissionError("scope denied")
            records[e["incident_id"]]=dict(e)
        return records

    def record(self,event,checkpoint,*,roles):
        if not isinstance(roles,(set,frozenset)) or "analyst" not in roles:
            raise PermissionError("analyst required")
        if event.get("tenant")!=self.tenant or event.get("synthetic") is not True:
            raise PermissionError("scope denied")
        fields=("incident_id","account_id","evidence_id")
        if any(not isinstance(event.get(k),str) or not event[k].strip() for k in fields):
            raise ValueError("invalid evidence identity")
        if event.get("severity") not in ("critical","review"):
            raise ValueError("invalid severity")
        clean={k:event[k] for k in fields}
        clean.update(tenant=self.tenant,synthetic=True,severity=event["severity"],state="open")
        for k in ("branch_id","city_id"):
            v=event.get(k)
            if v is not None and (not isinstance(v,str) or not v.strip()):
                raise ValueError("invalid scope")
            clean[k]=v
        with sqlite3.connect(self.path) as db:
            records=self._events(self._load(db),checkpoint)
        if clean["incident_id"] in records:
            raise ValueError("existing incident")
        return self.append(clean,checkpoint)

    def history(self,checkpoint,*,roles,active_accounts,active_branches):
        if not isinstance(roles,(set,frozenset)) or "analyst" not in roles:
            raise PermissionError("analyst required")
        with sqlite3.connect(self.path) as db:
            records=self._events(self._load(db),checkpoint)
        return [dict(e,source_active=e["account_id"] in active_accounts,
                     branch_active=None if e["branch_id"] is None else e["branch_id"] in active_branches)
                for e in records.values()]

    def transition(self,incident_id,action,checkpoint,*,roles,actor,evidence_id,owner=None):
        """Manual synthetic workflow; evidence references are not independently verified."""
        if not isinstance(roles,(set,frozenset)) or "reviewer" not in roles:
            raise PermissionError("reviewer required")
        if any(not isinstance(v,str) or not v.strip() for v in (actor,evidence_id)):
            raise ValueError("actor and evidence required")
        with sqlite3.connect(self.path) as db:
            records=self._events(self._load(db),checkpoint)
        if incident_id not in records:
            raise ValueError("unknown incident")
        e=records[incident_id]
        transitions={("open","assign"):"assigned",("assigned","start"):"treating",
                     ("treating","verify"):"verification",("verification","close"):"closed",
                     ("verification","retry"):"treating",("closed","reopen"):"open"}
        state=transitions.get((e["state"],action))
        if state is None:
            raise ValueError("invalid transition")
        if action=="assign":
            if not isinstance(owner,str) or not owner.strip():
                raise ValueError("owner required")
            e["owner"]=owner
        if action=="close" and actor==e.get("owner"):
            raise PermissionError("independent reviewer required")
        if action in ("verify","close","reopen") and evidence_id in (e["evidence_id"],e.get("transition_evidence")):
            raise ValueError("new evidence required")
        e.update(state=state,action=action,actor=actor,transition_evidence=evidence_id)
        return self.append(e,checkpoint)
