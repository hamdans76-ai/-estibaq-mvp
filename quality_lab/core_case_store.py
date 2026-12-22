"""SQLite lab case persistence. Caller authenticates roles and holds trusted heads.

The external head is never inferred from database rows. Only synthetic CaseTimeline
transitions are accepted. Database/key/checkpoint management is not production auth.
"""
import json
import sqlite3
from contextlib import closing
from quality_lab.core_audit_chain import AuditChain
from quality_lab.core_case_timeline import CaseTimeline

MAX_EVENTS=1000
ROLES={
    "open":"analyst","acknowledge":"analyst","assign":"analyst","reassign":"analyst",
    "implement":"case_owner","measure":"case_verifier","close":"case_reviewer",
}


def _checkpoint(value):
    if (not isinstance(value,tuple) or len(value)!=2 or type(value[0]) is not int
            or not 0<=value[0]<=MAX_EVENTS or not isinstance(value[1],str)
            or len(value[1])!=64 or any(c not in "0123456789abcdef" for c in value[1])
            or (value[0]==0 and value[1]!="0"*64)):
        raise ValueError("invalid trusted case checkpoint")
    return value


def empty_checkpoint():
    return (0,"0"*64)


class CaseStore:
    """Append-only API for scoped synthetic cases; no update/delete operation."""
    def __init__(self,path,key):
        AuditChain(key)
        self._key=key
        self.path=path
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS case_events_v1 (
                tenant TEXT NOT NULL, service TEXT NOT NULL, channel TEXT NOT NULL,
                case_id TEXT NOT NULL, seq INTEGER NOT NULL CHECK(seq>0),
                entry TEXT NOT NULL, PRIMARY KEY(tenant,service,channel,case_id,seq))""")

    def _timeline(self,scope,case_id,category,categories,tenant,roles,actor,role):
        case=CaseTimeline(scope,case_id,category,self._key,categories=categories)
        case._auth(tenant,roles,actor,role)
        return case

    @staticmethod
    def _identity(case):
        return (case.scope.tenant,case.scope.service,case.scope.channel,case.case_id)

    def _load(self,db,case,checkpoint):
        records=db.execute("""SELECT seq,entry FROM case_events_v1
            WHERE tenant=? AND service=? AND channel=? AND case_id=?
            ORDER BY seq LIMIT ?""",(*self._identity(case),MAX_EVENTS+1)).fetchall()
        if len(records)>MAX_EVENTS:
            raise ValueError("case event limit exceeded")
        try:
            for expected,(seq,raw) in enumerate(records,1):
                entry=json.loads(raw)
                if seq!=expected or not isinstance(entry,dict) or entry.get("seq")!=seq:
                    raise ValueError("case row sequence mismatch")
                case._chain.entries.append(entry)
        except (TypeError,ValueError,RecursionError) as error:
            raise ValueError("invalid stored case event") from error
        # Authenticated chain + context (including taxonomy) must match the
        # caller's external trusted head, even if the DB is empty or rolled back.
        case._events(checkpoint)

    def apply(self,scope,case_id,category,checkpoint,operation,*args,
              tenant,roles,actor,now,categories=None):
        if not isinstance(operation,str) or operation not in ROLES:
            raise ValueError("unsupported case operation")
        case=self._timeline(scope,case_id,category,categories,tenant,roles,actor,ROLES[operation])
        if operation=="measure" and "analyst" not in roles:
            raise PermissionError("measurement analyst required")
        checkpoint=_checkpoint(checkpoint)
        if checkpoint[0]>=MAX_EVENTS:
            raise ValueError("case event limit reached; separate review required")
        with closing(sqlite3.connect(self.path)) as db, db:
            # The writer lock covers verification, transition and append.
            # A concurrent/stale caller cannot overwrite a committed event.
            db.execute("BEGIN IMMEDIATE")
            self._load(db,case,checkpoint)
            new_head=getattr(case,operation)(*args,tenant=tenant,roles=roles,actor=actor,
                                             now=now,checkpoint=checkpoint)
            if new_head[0]!=checkpoint[0]+1 or not case._chain.verify(new_head):
                raise ValueError("invalid case append")
            entry=case._chain.entries[-1]
            db.execute("""INSERT INTO case_events_v1
                (tenant,service,channel,case_id,seq,entry) VALUES (?,?,?,?,?,?)""",
                (*self._identity(case),entry["seq"],json.dumps(entry,allow_nan=False)))
        # Return only after SQLite commits. The trusted caller must durably
        # record this new head; DB commit and external head are not atomic.
        return new_head

    def summary(self,scope,case_id,category,checkpoint,*,tenant,roles,actor,categories=None):
        case=self._timeline(scope,case_id,category,categories,tenant,roles,actor,"analyst")
        checkpoint=_checkpoint(checkpoint)
        with closing(sqlite3.connect(self.path)) as db:
            self._load(db,case,checkpoint)
            return case.summary(tenant=tenant,roles=roles,actor=actor,checkpoint=checkpoint)
