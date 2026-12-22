"""Persistent synthetic source registry. Same local SQLite file as case ledger."""
import json
import sqlite3
from contextlib import closing
from quality_lab.core_audit_chain import AuditChain
from quality_lab.core_case_store import _checkpoint
from quality_lab.core_source_registry import SourceRegistry,MAX_EVENTS

ROLES={"register":"source_registrar","attest":"source_verifier","revoke":"source_verifier",
       "submit":"evidence_submitter","review":"evidence_reviewer","withdraw":"evidence_reviewer"}


class SourceStore:
    def __init__(self,path,key):
        AuditChain(key)
        self.path=path
        self._key=key
        with closing(sqlite3.connect(path)) as db,db:
            db.execute("""CREATE TABLE IF NOT EXISTS source_events_v1 (
                tenant TEXT NOT NULL, service TEXT NOT NULL, channel TEXT NOT NULL,
                registry_id TEXT NOT NULL, seq INTEGER NOT NULL CHECK(seq>0),
                entry TEXT NOT NULL, PRIMARY KEY(tenant,service,channel,registry_id,seq))""")

    def _registry(self,scope,registry_id,tenant,roles,actor,role):
        registry=SourceRegistry(scope,registry_id,self._key)
        registry._auth(tenant,roles,actor,role)
        return registry

    @staticmethod
    def _identity(registry):
        return (*registry._context(),registry.registry_id)

    def _load(self,db,registry,checkpoint):
        checkpoint=_checkpoint(checkpoint)
        rows=db.execute("""SELECT seq,entry FROM source_events_v1
            WHERE tenant=? AND service=? AND channel=? AND registry_id=?
            ORDER BY seq LIMIT ?""",(*self._identity(registry),MAX_EVENTS+1)).fetchall()
        if len(rows)>MAX_EVENTS:
            raise ValueError("source event limit")
        try:
            for expected,(seq,raw) in enumerate(rows,1):
                entry=json.loads(raw)
                if seq!=expected or not isinstance(entry,dict) or entry.get("seq")!=seq:
                    raise ValueError("source sequence mismatch")
                registry._chain.entries.append(entry)
        except (TypeError,ValueError,RecursionError) as error:
            raise ValueError("invalid stored source event") from error
        registry._events(checkpoint)

    def apply(self,scope,registry_id,checkpoint,operation,*args,tenant,roles,actor,now,**options):
        if not isinstance(operation,str) or operation not in ROLES:
            raise ValueError("unsupported source operation")
        if set(options)-({"rights_ref"} if operation=="review" else set()):
            raise ValueError("unsupported source options")
        registry=self._registry(scope,registry_id,tenant,roles,actor,ROLES[operation])
        checkpoint=_checkpoint(checkpoint)
        if checkpoint[0]>=MAX_EVENTS:
            raise ValueError("source event limit")
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("BEGIN IMMEDIATE")
            self._load(db,registry,checkpoint)
            head=getattr(registry,operation)(*args,tenant=tenant,roles=roles,actor=actor,
                                             now=now,checkpoint=checkpoint,**options)
            if head[0]!=checkpoint[0]+1 or not registry._chain.verify(head):
                raise ValueError("invalid source append")
            entry=registry._chain.entries[-1]
            db.execute("""INSERT INTO source_events_v1
                (tenant,service,channel,registry_id,seq,entry) VALUES (?,?,?,?,?,?)""",
                (*self._identity(registry),entry["seq"],json.dumps(entry,allow_nan=False)))
        return head

    def receipt(self,scope,registry_id,checkpoint,evidence_id,*,tenant,roles,actor):
        registry=self._registry(scope,registry_id,tenant,roles,actor,"analyst")
        with closing(sqlite3.connect(self.path)) as db:
            self._load(db,registry,checkpoint)
            return registry.receipt(evidence_id,tenant=tenant,roles=roles,actor=actor,checkpoint=checkpoint)
