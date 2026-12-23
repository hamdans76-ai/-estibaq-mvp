"""Durable synthetic pilot registry and access journal, not production IAM.

Trusted operator retains checkpoint/key outside SQLite and supplies authenticated
admin/principal, server time and a bounded offline aggregate reader. A writer
transaction serializes configuration updates and result/audit completion.
Raw IDs in CONFIG events are fictional; access events are pseudonymous.
"""
from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime
import hashlib
import hmac
import json
import sqlite3

from quality_lab.core_audit_chain import AuditChain
from quality_lab.core_membership import Membership
from quality_lab.core_pilot import PilotPlan
from quality_lab.core_pilot_access import (
    PilotEntry,PilotGrant,PURPOSE,plan_binding,run_pilot_authorized,
)
from quality_lab.service_quality import Scope

MAX_EVENTS = 1000
MAX_CONFIG_BYTES = 65536
MAX_EVENT_BYTES = 2*MAX_CONFIG_BYTES
MAX_CONFIG_RECORDS = 100
ROLES = {"analyst","viewer","model_reviewer"}


@dataclass(frozen=True)
class PilotConfig:
    memberships: tuple[Membership,...] = ()
    registry: tuple[PilotEntry,...] = ()
    grants: tuple[PilotGrant,...] = ()
    synthetic: bool = True


@dataclass(frozen=True)
class PilotRun:
    outcome: str
    result: dict | None
    checkpoint: tuple


@dataclass(frozen=True)
class HandoffRecovery:
    status: str
    checkpoint: tuple


def empty_checkpoint():
    return (0,"0"*64)


def _hex(v):
    return isinstance(v,str) and len(v)==64 and all(c in "0123456789abcdef" for c in v)


def _head(v):
    if (not isinstance(v,tuple) or len(v)!=2 or type(v[0]) is not int
            or not 0<=v[0]<=MAX_EVENTS or not _hex(v[1])
            or (v[0]==0 and v[1]!="0"*64)):
        raise ValueError("invalid trusted pilot checkpoint")
    return v


def _fictional(value,prefix):
    return (isinstance(value,str) and value.startswith(prefix) and
            prefix!=value and len(value)<=100 and value.isascii() and
            all(c.isalnum() or c in "_-" for c in value))


def _aware(value):
    return isinstance(value,datetime) and value.utcoffset() is not None


def _canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)


def _encode(config):
    if (type(config) is not PilotConfig or config.synthetic is not True
            or any(type(l) is not tuple or len(l)>MAX_CONFIG_RECORDS
                   for l in (config.memberships,config.registry,config.grants))):
        raise ValueError("invalid synthetic configuration")
    members,entries,grants=[],[],[]
    seen=set()
    for m in config.memberships:
        if (type(m) is not Membership or not _fictional(m.principal,"synthetic-")
                or not _fictional(m.tenant,"pilot-demo-")
                or type(m.roles) is not frozenset or not m.roles.issubset(ROLES)
                or not _aware(m.expires_at) or type(m.revoked) is not bool
                or (m.principal,m.tenant) in seen):
            raise ValueError("invalid synthetic membership")
        seen.add((m.principal,m.tenant))
        members.append([m.principal,m.tenant,sorted(m.roles),
                        m.expires_at.isoformat(),m.revoked])
    seen=set()
    for e in config.registry:
        if (type(e) is not PilotEntry or not _fictional(e.pilot_id,"demo-")
                or type(e.enabled) is not bool or e.pilot_id in seen):
            raise ValueError("invalid synthetic pilot entry")
        plan_binding(e)
        s=e.plan.scope
        if not _fictional(s.tenant,"pilot-demo-"):
            raise ValueError("invalid synthetic tenant scope")
        seen.add(e.pilot_id)
        entries.append([e.pilot_id,e.revision,e.enabled,s.tenant,s.service,
                        s.channel,e.plan.start.isoformat(),list(e.plan.strata)])
    seen=set()
    for g in config.grants:
        if (type(g) is not PilotGrant or not _fictional(g.principal,"synthetic-")
                or not _fictional(g.pilot_id,"demo-") or not _hex(g.binding)
                or not _aware(g.not_before) or not _aware(g.expires_at)
                or not g.not_before<g.expires_at or type(g.revoked) is not bool
                or g.purpose!=PURPOSE or (g.principal,g.pilot_id) in seen):
            raise ValueError("invalid synthetic grant")
        seen.add((g.principal,g.pilot_id))
        grants.append([g.principal,g.pilot_id,g.binding,g.not_before.isoformat(),
                       g.expires_at.isoformat(),g.purpose,g.revoked])
    result=dict(memberships=members,registry=entries,grants=grants,synthetic=True)
    if len(_canonical(result).encode())>MAX_CONFIG_BYTES:
        raise ValueError("synthetic configuration too large")
    return result


def _decode(data):
    try:
        config=PilotConfig(
            tuple(Membership(p,t,frozenset(r),datetime.fromisoformat(x),v)
                  for p,t,r,x,v in data["memberships"]),
            tuple(PilotEntry(p,rev,PilotPlan(Scope(t,s,c),date.fromisoformat(d),tuple(groups)),enabled)
                  for p,rev,enabled,t,s,c,d,groups in data["registry"]),
            tuple(PilotGrant(p,i,b,datetime.fromisoformat(n),datetime.fromisoformat(x),u,v)
                  for p,i,b,n,x,u,v in data["grants"]),
        )
        if _canonical(_encode(config))!=_canonical(data):
            raise ValueError("noncanonical synthetic configuration")
        return config
    except (KeyError,TypeError,ValueError,AttributeError,RecursionError):
        raise ValueError("invalid stored synthetic configuration") from None


class PilotStore:
    """Bounded single SQLite journal with caller-held trusted checkpoint.

    One independent key/id per logical journal; no automatic trust of DB head.
    Configuration API is a trusted admin adapter, not real identity verification.
    A request interrupted before commit leaves neither result nor audit.
    Optional independently retained signed intent permits exact head recovery;
    without it a lost external checkpoint fails closed.
    """
    def __init__(self,path,key,store_id):
        if not isinstance(key,bytes) or len(key)<32 or not _fictional(store_id,"demo-"):
            raise ValueError("invalid synthetic store configuration")
        self.path=path
        self._chain_key=hmac.new(key,b"pilot-journal-v1\x00"+store_id.encode(),hashlib.sha256).digest()
        self._audit_key=hmac.new(key,b"pilot-audit-v1\x00"+store_id.encode(),hashlib.sha256).digest()
        self._handoff_key=hmac.new(key,b"pilot-handoff-v1\x00"+store_id.encode(),hashlib.sha256).digest()
        with closing(sqlite3.connect(path,timeout=5)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS pilot_events_v1 (
                seq INTEGER PRIMARY KEY CHECK(seq>0), entry TEXT NOT NULL)""")

    def _load(self,db,checkpoint):
        checkpoint=_head(checkpoint)
        chain=AuditChain(self._chain_key)
        records=db.execute("SELECT seq,entry FROM pilot_events_v1 ORDER BY seq LIMIT ?",
                           (MAX_EVENTS+1,)).fetchall()
        if len(records)>MAX_EVENTS:
            raise ValueError("pilot journal limit exceeded")
        try:
            for expected,(seq,raw) in enumerate(records,1):
                if seq!=expected or not isinstance(raw,str) or len(raw.encode())>MAX_EVENT_BYTES:
                    raise ValueError("invalid pilot journal row")
                e=json.loads(raw)
                if type(e) is not dict or e.get("seq")!=seq or set(e)!={"seq","previous","event","mac"}:
                    raise ValueError("invalid pilot journal entry")
                chain.entries.append(e)
            if not chain.verify(checkpoint):
                raise ValueError("pilot journal checkpoint mismatch")
            config=PilotConfig()
            for e in chain.entries:
                event=e["event"]
                if type(event) is not dict or set(event)!={"kind","data"}:
                    raise ValueError("invalid pilot event")
                if event["kind"]=="config":
                    config=_decode(event["data"])
                elif event["kind"]!="access":
                    raise ValueError("invalid pilot event kind")
            return chain,config
        except (ValueError,TypeError,KeyError,AttributeError,RecursionError):
            raise ValueError("invalid pilot journal or checkpoint") from None

    def _append(self,db,chain,event):
        if len(chain.entries)>=MAX_EVENTS:
            raise ValueError("pilot journal limit reached")
        chain.append(event)
        entry=chain.entries[-1]
        raw=_canonical(entry)
        if len(raw.encode())>MAX_EVENT_BYTES:
            raise ValueError("pilot event too large")
        db.execute("INSERT INTO pilot_events_v1(seq,entry) VALUES (?,?)",(entry["seq"],raw))

    def verify(self,checkpoint):
        try:
            with closing(sqlite3.connect(self.path,timeout=5)) as db:
                self._load(db,checkpoint)
            return True
        except (ValueError,TypeError,sqlite3.DatabaseError):
            return False

    def _handoff_mac(self,body):
        return hmac.new(self._handoff_key,_canonical(body).encode(),hashlib.sha256).hexdigest()

    def _stage_handoff(self,sink,base,head,operation):
        if sink is None:
            return
        body=dict(version="pilot-handoff-v1",base=list(base),next=list(head),operation=operation)
        sink(dict(body=body,mac=self._handoff_mac(body)))

    def _verify_ticket(self,ticket):
        try:
            if not isinstance(ticket,dict) or set(ticket)!={"body","mac"} or not _hex(ticket["mac"]):
                raise ValueError()
            raw=_canonical(ticket)
            if len(raw.encode())>4096:
                raise ValueError()
            # Canonical snapshot prevents mutable caller data changing mid-recovery.
            t=json.loads(raw)
            b=t["body"]
            if type(b) is not dict or set(b)!={"version","base","next","operation"}:
                raise ValueError()
            if b["version"]!="pilot-handoff-v1" or b["operation"] not in {"configure","run"}:
                raise ValueError()
            if type(b["base"]) is not list or type(b["next"]) is not list:
                raise ValueError()
            base,next_head=_head(tuple(b["base"])),_head(tuple(b["next"]))
            length=next_head[0]-base[0]
            if length not in ({"configure":{1},"run":{2,3}}[b["operation"]]):
                raise ValueError()
            if not hmac.compare_digest(t["mac"],self._handoff_mac(b)):
                raise ValueError()
            return base,next_head,b["operation"]
        except (ValueError,TypeError,KeyError,AttributeError,RecursionError):
            raise ValueError("invalid pilot handoff ticket") from None

    def recover_handoff(self,checkpoint,ticket):
        """Confirm exact externally prepared head, or confirm no commit.

        No source read, replay, registry change, result return, or trust of
        arbitrary DB head. Only a trusted prior/intended checkpoint is accepted.
        Caller is responsible for durable checkpoint handoff and serialization.
        """
        checkpoint=_head(checkpoint)
        base,next_head,operation=self._verify_ticket(ticket)
        if checkpoint not in (base,next_head):
            raise ValueError("handoff does not match trusted checkpoint")
        with closing(sqlite3.connect(self.path,timeout=5)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if checkpoint==base:
                try:
                    self._load(db,base)
                except ValueError:
                    pass
                else:
                    return HandoffRecovery("not_committed",base)
            try:
                chain,_=self._load(db,next_head)
                prefix=(base[0],chain.entries[base[0]-1]["mac"]) if base[0] else empty_checkpoint()
                if prefix!=base:
                    raise ValueError()
                suffix=[e["event"] for e in chain.entries[base[0]:]]
                if operation=="configure":
                    if len(suffix)!=1 or suffix[0]["kind"]!="config":
                        raise ValueError()
                else:
                    if any(e["kind"]!="access" for e in suffix):
                        raise ValueError()
                    outcomes=[e["data"]["outcome"] for e in suffix]
                    if outcomes not in (["attempt","denied"],["attempt","error"],
                                        ["attempt","authorized","completed"],
                                        ["attempt","authorized","error"]):
                        raise ValueError()
            except (ValueError,KeyError,TypeError,IndexError):
                raise ValueError("pilot handoff divergence") from None
            return HandoffRecovery("committed",next_head)

    def configure(self,checkpoint,config,*,roles,handoff_sink=None):
        """Trusted synthetic admin replaces complete authorization snapshot."""
        if not isinstance(roles,(set,frozenset)) or "pilot_admin" not in roles:
            raise PermissionError("pilot admin required")
        if handoff_sink is not None and not callable(handoff_sink):
            raise ValueError("invalid trusted handoff sink")
        data=_encode(config)
        with closing(sqlite3.connect(self.path,timeout=5)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            chain,_=self._load(db,checkpoint)
            self._append(db,chain,{"kind":"config","data":data})
            head=chain.checkpoint()
            self._stage_handoff(handoff_sink,checkpoint,head,"configure")
        return head

    def run(self,checkpoint,principal,pilot_id,now,*,read_aggregates,handoff_sink=None):
        """Commit access outcome and audit together; return result only after commit.

        The trusted provider must be short-running, read-only and offline.
        SQLite writer lock serializes config/revocation against entire request.
        """
        if (not _aware(now) or not callable(read_aggregates)
                or (handoff_sink is not None and not callable(handoff_sink))):
            raise ValueError("invalid trusted request")
        with closing(sqlite3.connect(self.path,timeout=5)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            chain,config=self._load(db,checkpoint)
            # Reserve enough space for attempt, authorized, completed/error.
            if len(chain.entries)>MAX_EVENTS-3:
                raise ValueError("pilot journal capacity insufficient")
            def audit(event):
                self._append(db,chain,{"kind":"access","data":event})
            try:
                result=run_pilot_authorized(principal,pilot_id,now,
                    memberships=config.memberships,registry=config.registry,grants=config.grants,
                    read_aggregates=read_aggregates,audit_sink=audit,audit_key=self._audit_key)
                outcome="completed"
            except PermissionError:
                outcome,result="denied",None
            except RuntimeError:
                outcome,result="error",None
            head=chain.checkpoint()
            self._stage_handoff(handoff_sink,checkpoint,head,"run")
        return PilotRun(outcome,result,head)
