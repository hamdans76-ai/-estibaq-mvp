"""SQLite lab case persistence. Caller authenticates roles and holds trusted heads.

The external head is never inferred from database rows. Only synthetic CaseTimeline
transitions are accepted. Database/key/checkpoint management is not production auth.
"""
import json
import hmac
import hashlib
import sqlite3
from contextlib import closing
from quality_lab.core_audit_chain import AuditChain
from quality_lab.core_case_timeline import CaseTimeline

MAX_EVENTS=1000
MAX_TICKET_BYTES=65536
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

    def _read(self,db,case):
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

    def _load(self,db,case,checkpoint):
        self._read(db,case)
        # Authenticated chain + context (including taxonomy) must match the
        # caller's external trusted head, even if the DB is empty or rolled back.
        case._events(checkpoint)

    def _authorized_operation(self,scope,case_id,category,checkpoint,operation,tenant,roles,actor,categories):
        if not isinstance(operation,str) or operation not in ROLES:
            raise ValueError("unsupported case operation")
        case=self._timeline(scope,case_id,category,categories,tenant,roles,actor,ROLES[operation])
        if operation=="measure" and "analyst" not in roles:
            raise PermissionError("measurement analyst required")
        checkpoint=_checkpoint(checkpoint)
        if checkpoint[0]>=MAX_EVENTS:
            raise ValueError("case event limit reached; separate review required")
        return case,checkpoint

    def _transition(self,case,checkpoint,operation,args,tenant,roles,actor,now):
        new_head=getattr(case,operation)(*args,tenant=tenant,roles=roles,actor=actor,
                                         now=now,checkpoint=checkpoint)
        if new_head[0]!=checkpoint[0]+1 or not case._chain.verify(new_head):
            raise ValueError("invalid case append")
        return new_head,case._chain.entries[-1]

    def _insert(self,db,case,entry):
        db.execute("""INSERT INTO case_events_v1
            (tenant,service,channel,case_id,seq,entry) VALUES (?,?,?,?,?,?)""",
            (*self._identity(case),entry["seq"],json.dumps(entry,allow_nan=False)))

    @staticmethod
    def _require_not_disposed(events):
        if any(e["event"]=="corrected_detection_disposed" for e in events):
            raise ValueError("historical case is frozen after disposition")

    @staticmethod
    def _require_linked_path(case,checkpoint,operation):
        events=case._events(checkpoint)
        CaseStore._require_not_disposed(events)
        if operation in ("measure","close") and any(e.get("provenance") is not None for e in events):
            raise ValueError("linked case requires current provenance gate")

    def apply(self,scope,case_id,category,checkpoint,operation,*args,
              tenant,roles,actor,now,categories=None):
        case,checkpoint=self._authorized_operation(scope,case_id,category,checkpoint,operation,tenant,roles,actor,categories)
        with closing(sqlite3.connect(self.path)) as db, db:
            # The writer lock covers verification, transition and append.
            # A concurrent/stale caller cannot overwrite a committed event.
            db.execute("BEGIN IMMEDIATE")
            self._load(db,case,checkpoint)
            self._require_linked_path(case,checkpoint,operation)
            new_head,entry=self._transition(case,checkpoint,operation,args,tenant,roles,actor,now)
            self._insert(db,case,entry)
        # Return only after SQLite commits. The trusted caller must durably
        # record this new head; DB commit and external head are not atomic.
        return new_head

    def _ticket_mac(self,body):
        data=json.dumps(body,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode("utf-8")
        return hmac.new(self._key,b"estibaq-case-prepared-v1\x00"+data,hashlib.sha256).hexdigest()

    def prepare(self,scope,case_id,category,checkpoint,operation,*args,
                tenant,roles,actor,now,categories=None):
        """Validate and sign one prospective event without writing case rows.

        Caller must durably keep the exact ticket outside the case database before
        invoking recover; the ticket is not a substitute for the trusted head.
        """
        case,checkpoint=self._authorized_operation(scope,case_id,category,checkpoint,operation,tenant,roles,actor,categories)
        with closing(sqlite3.connect(self.path)) as db:
            self._load(db,case,checkpoint)
            self._require_linked_path(case,checkpoint,operation)
            new_head,entry=self._transition(case,checkpoint,operation,args,tenant,roles,actor,now)
        body=dict(schema="case-prepared-v1",scope=list(self._identity(case)),category=category,
            taxonomy=sorted(case.categories),operation=operation,base=list(checkpoint),
            next=list(new_head),entry=entry)
        ticket=dict(body=body,mac=self._ticket_mac(body))
        if len(json.dumps(ticket,ensure_ascii=False).encode("utf-8"))>MAX_TICKET_BYTES:
            raise ValueError("recovery ticket too large")
        return ticket

    def recover(self,scope,case_id,category,checkpoint,ticket,*,tenant,roles,actor,categories=None):
        """Apply or confirm an independently retained authorized intent, idempotently.

        Never select the DB's latest head as trusted. Divergence fails closed.
        """
        case=self._timeline(scope,case_id,category,categories,tenant,roles,actor,"case_recovery")
        checkpoint=_checkpoint(checkpoint)
        if not isinstance(ticket,dict) or set(ticket)!={"body","mac"} or not isinstance(ticket["body"],dict):
            raise ValueError("invalid recovery ticket")
        try:
            # Take a private canonical snapshot of the caller-supplied intent.
            raw=json.dumps(ticket,ensure_ascii=False,allow_nan=False).encode("utf-8")
            if len(raw)>MAX_TICKET_BYTES:
                raise ValueError("recovery ticket too large")
            ticket=json.loads(raw)
            body=ticket["body"]
            valid=(isinstance(ticket["mac"],str) and hmac.compare_digest(ticket["mac"],self._ticket_mac(body))
                and body["schema"]=="case-prepared-v1" and body["scope"]==list(self._identity(case))
                and body["category"]==category and body["taxonomy"]==sorted(case.categories)
                and body["operation"] in ROLES and _checkpoint(tuple(body["base"]))==checkpoint)
            next_head=_checkpoint(tuple(body["next"]))
            entry=body["entry"]
            valid=valid and next_head[0]==checkpoint[0]+1 and entry["seq"]==next_head[0] and entry["mac"]==next_head[1]
        except (TypeError,ValueError,KeyError,RecursionError,OverflowError) as error:
            raise ValueError("invalid recovery ticket") from error
        if not valid:
            raise ValueError("invalid recovery ticket")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._read(db,case)
            count=len(case._chain.entries)
            if count==checkpoint[0]:
                case._events(checkpoint)
                case._chain.entries.append(entry)
                case._events(next_head)
                self._insert(db,case,entry)
                status="applied"
            elif count==next_head[0]:
                case._events(next_head)
                if case._chain.entries[-1]!=entry:
                    raise ValueError("recovery entry mismatch")
                status="already_committed"
            else:
                raise ValueError("recovery head diverged")
        return dict(status=status,checkpoint=next_head)

    def summary(self,scope,case_id,category,checkpoint,*,tenant,roles,actor,categories=None):
        case=self._timeline(scope,case_id,category,categories,tenant,roles,actor,"analyst")
        checkpoint=_checkpoint(checkpoint)
        with closing(sqlite3.connect(self.path)) as db:
            self._load(db,case,checkpoint)
            return case.summary(tenant=tenant,roles=roles,actor=actor,checkpoint=checkpoint)
