"""Persistent synthetic institutional onboarding laboratory.

Real RS256 verification and live SQL roles on each local transaction. No
password collection, external IdP, real data, external API or release action.
The trusted lab issuer is separate from this service. Every mutable object
has an exact tenant/service boundary; user input cannot select its provider.
"""
from contextlib import closing,contextmanager
from datetime import datetime,timedelta,timezone
import hashlib
import json
from math import hypot,isfinite
import os
from pathlib import Path
import re
import sqlite3

from quality_lab.core_institutional_auth import InstitutionalSessions,Identity,IdentitySnapshot
from quality_lab.core_gradual_integration import IntegrationBatch
from quality_lab.core_membership import Membership
from quality_lab.core_risk_runtime import execute_risk
from quality_lab.core_scoped_pipeline import ScopeGrant,ScopedBatch
from quality_lab.service_quality import Scope

ISSUER="https://identity.estibaq-onboarding.invalid"
AUDIENCE="estibaq-onboarding"
CLIENT="estibaq-onboarding-lab"
OPERATOR="synthetic-platform-operator"
CHANNELS=frozenset({"support","portal","survey","qr","x","tiktok"})
ROLES=frozenset({"analyst","source_approver","reviewer","viewer"})
MAX_ROWS=100
SLUG=re.compile(r"[a-z0-9][a-z0-9_-]{0,47}\Z")
SCHEMA="""
CREATE TABLE identity(subject TEXT PRIMARY KEY,principal TEXT UNIQUE NOT NULL,enabled INTEGER NOT NULL);
CREATE TABLE revoked_token(jti TEXT PRIMARY KEY);
CREATE TABLE org(tenant TEXT PRIMARY KEY,name TEXT NOT NULL,owner TEXT NOT NULL REFERENCES identity(principal));
CREATE TABLE org_profile(tenant TEXT PRIMARY KEY REFERENCES org, payload TEXT NOT NULL);
CREATE TABLE branch(tenant TEXT NOT NULL REFERENCES org, id TEXT NOT NULL,name TEXT NOT NULL,PRIMARY KEY(tenant,id));
CREATE TABLE branch_city(tenant TEXT NOT NULL, branch TEXT NOT NULL, city TEXT NOT NULL, PRIMARY KEY(tenant,branch), FOREIGN KEY(tenant,branch) REFERENCES branch(tenant,id));
CREATE TABLE department(tenant TEXT NOT NULL,branch TEXT NOT NULL,id TEXT NOT NULL,name TEXT NOT NULL,
 PRIMARY KEY(tenant,id),FOREIGN KEY(tenant,branch) REFERENCES branch(tenant,id));
CREATE TABLE service(tenant TEXT NOT NULL,department TEXT NOT NULL,id TEXT NOT NULL,name TEXT NOT NULL,
 PRIMARY KEY(tenant,id),FOREIGN KEY(tenant,department) REFERENCES department(tenant,id));
CREATE TABLE role(tenant TEXT NOT NULL,service TEXT NOT NULL,principal TEXT NOT NULL REFERENCES identity(principal),
 role TEXT NOT NULL,enabled INTEGER NOT NULL,PRIMARY KEY(tenant,service,principal,role),
 FOREIGN KEY(tenant,service) REFERENCES service(tenant,id));
CREATE TABLE source(tenant TEXT NOT NULL,service TEXT NOT NULL,id TEXT NOT NULL,channel TEXT NOT NULL,
 name TEXT NOT NULL,permission_ref TEXT NOT NULL,registered_by TEXT NOT NULL,approved_by TEXT,
 status TEXT NOT NULL,PRIMARY KEY(tenant,service,id),FOREIGN KEY(tenant,service) REFERENCES service(tenant,id));
CREATE TABLE pilot(tenant TEXT NOT NULL,service TEXT NOT NULL,id TEXT NOT NULL,start TEXT NOT NULL,
 end TEXT NOT NULL,status TEXT NOT NULL,PRIMARY KEY(tenant,service,id),
 FOREIGN KEY(tenant,service) REFERENCES service(tenant,id));
CREATE UNIQUE INDEX one_active ON pilot(tenant,service) WHERE status='active';
CREATE TABLE complaint(tenant TEXT NOT NULL,service TEXT NOT NULL,pilot TEXT NOT NULL,source TEXT NOT NULL,
 id TEXT NOT NULL,author TEXT NOT NULL,text TEXT NOT NULL,stamp TEXT NOT NULL,digest TEXT NOT NULL,
 PRIMARY KEY(tenant,service,source,id),FOREIGN KEY(tenant,service,source) REFERENCES source(tenant,service,id),
 FOREIGN KEY(tenant,service,pilot) REFERENCES pilot(tenant,service,id));
CREATE TABLE review_run(tenant TEXT NOT NULL,service TEXT NOT NULL,pilot TEXT NOT NULL,channel TEXT NOT NULL,
 id TEXT NOT NULL,stamp TEXT NOT NULL,summary TEXT NOT NULL,PRIMARY KEY(tenant,service,id),
 FOREIGN KEY(tenant,service,pilot) REFERENCES pilot(tenant,service,id));
CREATE TABLE alert(tenant TEXT NOT NULL,service TEXT NOT NULL,id TEXT NOT NULL,run TEXT NOT NULL,issue TEXT NOT NULL,
 tier TEXT NOT NULL,status TEXT NOT NULL,action TEXT,actor TEXT,result TEXT,reviewer TEXT,
 PRIMARY KEY(tenant,service,id),FOREIGN KEY(tenant,service,run) REFERENCES review_run(tenant,service,id));
CREATE TABLE event(id INTEGER PRIMARY KEY,tenant TEXT NOT NULL,service TEXT NOT NULL,actor TEXT NOT NULL,
 kind TEXT NOT NULL,stamp TEXT NOT NULL,ref TEXT NOT NULL);
"""


def _slug(x):
    if type(x) is not str or SLUG.fullmatch(x) is None:
        raise ValueError("invalid identifier")
    return x


def _text(x,n=200):
    if type(x) is not str or not 1<=len(x)<=n or x!=x.strip() or any(ord(c)<32 for c in x):
        raise ValueError("invalid lab text")
    return x


def _tenant(x):
    if not _slug(x).startswith("pilot-demo-"):
        raise ValueError("synthetic tenant only")
    return x


def _principal(x):
    if not _slug(x).startswith("synthetic-"):
        raise ValueError("synthetic principal only")
    return x


def _canonical(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)


def _hash(x):
    return hashlib.sha256(_canonical(x).encode()).hexdigest()


def initialize(path):
    """Trusted offline initial provisioning only; no auto-adoption or overwrite."""
    p=Path(path)
    fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
    os.close(fd)
    with closing(sqlite3.connect(p)) as db,db:
        db.executescript(SCHEMA)
        db.execute("INSERT INTO identity VALUES (?,?,1)",(OPERATOR,OPERATOR))


def _identity(db):
    rows=db.execute("SELECT subject,principal,enabled FROM identity LIMIT 1001").fetchall()
    revoked=db.execute("SELECT jti FROM revoked_token LIMIT 1001").fetchall()
    return IdentitySnapshot(tuple(Identity(r[0],r[1],r[2]==1) for r in rows),tuple(r[0] for r in revoked))


def _one(db,query,params):
    row=db.execute(query,params).fetchone()
    if row is None:
        raise PermissionError("scope unavailable")
    return row


class Onboarding:
    def __init__(self,path,*,keys,audit_key,clock=None,encoder=None):
        p=Path(path)
        if not p.is_file() or p.is_symlink() or not callable(keys) or type(audit_key) is not bytes or len(audit_key)<32:
            raise ValueError("invalid trusted local configuration")
        if encoder is not None and not callable(encoder):
            raise ValueError("invalid trusted encoder")
        self._path=p.resolve(strict=True)
        self._keys=keys
        self._key=audit_key
        self._clock=clock or (lambda:datetime.now(timezone.utc))
        self._encoder=encoder

    @contextmanager
    def _tx(self,token):
        # One SQLite transaction for current identity, authorization, data and
        # event. Local serialized writers; not distributed IAM or RLS.
        with closing(sqlite3.connect(self._path.as_uri()+"?mode=rw",uri=True,timeout=3)) as db,db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            now=self._clock()
            if not isinstance(now,datetime) or now.utcoffset() is None:
                raise ValueError("invalid clock")
            now=now.astimezone(timezone.utc)
            sessions=InstitutionalSessions(issuer=ISSUER,audience=AUDIENCE,client_id=CLIENT,
                        keys=self._keys,directory=lambda:_identity(db))
            actor=sessions.authenticate(token,now)
            yield db,actor,now

    @staticmethod
    def _operator(actor):
        if actor!=OPERATOR:
            raise PermissionError("operator required")

    @staticmethod
    def _owner(db,actor,tenant):
        _tenant(tenant)
        if _one(db,"SELECT owner FROM org WHERE tenant=?",(tenant,))[0]!=actor:
            raise PermissionError("organization owner required")

    @staticmethod
    def _service(db,tenant,service):
        _tenant(tenant);_slug(service)
        _one(db,"SELECT id FROM service WHERE tenant=? AND id=?",(tenant,service))

    def _allowed(self,db,actor,tenant,service,roles,owner=False):
        self._service(db,tenant,service)
        if owner and _one(db,"SELECT owner FROM org WHERE tenant=?",(tenant,))[0]==actor:
            return
        actual={r[0] for r in db.execute("SELECT role FROM role WHERE tenant=? AND service=? AND principal=? AND enabled=1",
                                        (tenant,service,actor))}
        if not actual.intersection(roles):
            raise PermissionError("service permission denied")

    @staticmethod
    def _event(db,actor,now,tenant,service,kind,ref):
        db.execute("INSERT INTO event(tenant,service,actor,kind,stamp,ref) VALUES (?,?,?,?,?,?)",
                   (tenant,service,actor,kind,now.isoformat(),ref))

    def register_identity(self,token,principal):
        _principal(principal)
        with self._tx(token) as (db,actor,now):
            self._operator(actor)
            if db.execute("SELECT count(*) FROM identity").fetchone()[0]>=1000:
                raise ValueError("identity limit")
            db.execute("INSERT INTO identity VALUES (?,?,1)",(principal,principal))
            self._event(db,actor,now,"","","identity_registered",principal)

    def revoke_identity(self,token,principal):
        _principal(principal)
        with self._tx(token) as (db,actor,now):
            self._operator(actor)
            if principal==OPERATOR:
                raise ValueError("operator cannot revoke itself")
            if db.execute("UPDATE identity SET enabled=0 WHERE principal=? AND enabled=1",(principal,)).rowcount!=1:
                raise ValueError("unknown or inactive identity")
            self._event(db,actor,now,"","","identity_revoked",principal)

    def create_org(self,token,tenant,name,owner):
        _tenant(tenant);_text(name);_principal(owner)
        with self._tx(token) as (db,actor,now):
            self._operator(actor)
            if owner==OPERATOR or _one(db,"SELECT enabled FROM identity WHERE principal=?",(owner,))[0]!=1:
                raise ValueError("active separate owner required")
            if db.execute("SELECT count(*) FROM org").fetchone()[0]>=32:
                raise ValueError("organization limit")
            db.execute("INSERT INTO org VALUES (?,?,?)",(tenant,name,owner))
            self._event(db,actor,now,tenant,"","organization_created",tenant)

    def save_profile(self,token,tenant,name,country,sector,branch_count):
        from quality_lab.connect_org_profile import profile
        with self._tx(token) as (db,a,n):
            self._owner(db,a,tenant)
            data=profile(name,country,sector,branch_count,tenant=tenant,roles={"owner"})
            db.execute("INSERT INTO org_profile VALUES (?,?) ON CONFLICT(tenant) DO UPDATE SET payload=excluded.payload",(tenant,_canonical(data)))
            db.execute("UPDATE org SET name=? WHERE tenant=?",(data["name"],tenant))
            self._event(db,a,n,tenant,"","profile_saved",tenant)
            return data

    def read_profile(self,token,tenant):
        with self._tx(token) as (db,a,n):
            self._owner(db,a,tenant)
            row=db.execute("SELECT payload FROM org_profile WHERE tenant=?",(tenant,)).fetchone()
            return json.loads(row[0]) if row else None

    def import_branches(self,token,tenant,rows):
        """Atomic, repeatable import of reviewed synthetic branch identifiers."""
        if type(rows) is not tuple or not 1<=len(rows)<=100:
            raise ValueError("bounded branch batch required")
        with self._tx(token) as (db,a,n):
            self._owner(db,a,tenant)
            seen=set()
            inserted=0
            for id,name in rows:
                _slug(id);_text(name)
                if id in seen:
                    raise ValueError("duplicate branch identifier")
                seen.add(id)
                prior=db.execute("SELECT name FROM branch WHERE tenant=? AND id=?",(tenant,id)).fetchone()
                if prior:
                    if prior[0]!=name:
                        raise ValueError("conflicting branch name")
                    continue
                db.execute("INSERT INTO branch VALUES (?,?,?)",(tenant,id,name))
                self._event(db,a,n,tenant,"","branch_added",id)
                inserted+=1
            return inserted

    def set_branch_city(self,token,tenant,branch,city):
        _slug(branch);_text(city,120)
        with self._tx(token) as (db,a,n):
            self._owner(db,a,tenant)
            _one(db,"SELECT id FROM branch WHERE tenant=? AND id=?",(tenant,branch))
            db.execute("INSERT INTO branch_city VALUES (?,?,?) ON CONFLICT(tenant,branch) DO UPDATE SET city=excluded.city",(tenant,branch,city))
            self._event(db,a,n,tenant,"","branch_city_saved",branch)

    def branch_cities(self,token,tenant):
        with self._tx(token) as (db,a,n):
            self._owner(db,a,tenant)
            return db.execute("SELECT branch,city FROM branch_city WHERE tenant=? ORDER BY branch",(tenant,)).fetchall()

    def add_branch(self,token,tenant,id,name):
        _slug(id);_text(name)
        with self._tx(token) as (db,a,n):
            self._owner(db,a,tenant)
            db.execute("INSERT INTO branch VALUES (?,?,?)",(tenant,id,name))
            self._event(db,a,n,tenant,"","branch_added",id)

    def add_department(self,token,tenant,branch,id,name):
        _slug(branch);_slug(id);_text(name)
        with self._tx(token) as (db,a,n):
            self._owner(db,a,tenant)
            _one(db,"SELECT id FROM branch WHERE tenant=? AND id=?",(tenant,branch))
            db.execute("INSERT INTO department VALUES (?,?,?,?)",(tenant,branch,id,name))
            self._event(db,a,n,tenant,"","department_added",id)

    def add_service(self,token,tenant,department,id,name):
        _slug(department);_slug(id);_text(name)
        with self._tx(token) as (db,a,n):
            self._owner(db,a,tenant)
            _one(db,"SELECT id FROM department WHERE tenant=? AND id=?",(tenant,department))
            db.execute("INSERT INTO service VALUES (?,?,?,?)",(tenant,department,id,name))
            self._event(db,a,n,tenant,id,"service_added",id)

    def assign(self,token,tenant,service,principal,role,enabled=True):
        _principal(principal)
        if role not in ROLES or type(enabled) is not bool or principal==OPERATOR:
            raise ValueError("invalid scoped role")
        with self._tx(token) as (db,a,n):
            self._owner(db,a,tenant);self._service(db,tenant,service)
            if enabled and _one(db,"SELECT enabled FROM identity WHERE principal=?",(principal,))[0]!=1:
                raise ValueError("active identity required")
            db.execute("INSERT INTO role VALUES (?,?,?,?,?) ON CONFLICT(tenant,service,principal,role) DO UPDATE SET enabled=excluded.enabled",
                       (tenant,service,principal,role,int(enabled)))
            self._event(db,a,n,tenant,service,"role_granted" if enabled else "role_revoked",principal+":"+role)

    def source_scope(self,token,tenant,service):
        """Read authoritative source hierarchy without inferring customer location."""
        with self._tx(token) as (db,a,n):
            self._allowed(db,a,tenant,service,ROLES,owner=True)
            rows=db.execute("""SELECT s.id,s.channel,s.status,v.id,d.id,b.id,c.city
                FROM source s JOIN service v ON v.tenant=s.tenant AND v.id=s.service
                JOIN department d ON d.tenant=v.tenant AND d.id=v.department
                JOIN branch b ON b.tenant=d.tenant AND b.id=d.branch
                LEFT JOIN branch_city c ON c.tenant=b.tenant AND c.branch=b.id
                WHERE s.tenant=? AND s.service=? ORDER BY s.id""",(tenant,service)).fetchall()
            return [dict(zip(("source","channel","status","service","department","branch","city"),row)) for row in rows]

    def register_source(self,token,tenant,service,id,channel,name,permission_ref):
        _slug(id);_text(name);_text(permission_ref)
        if channel not in CHANNELS:
            raise ValueError("invalid source type")
        with self._tx(token) as (db,a,n):
            self._owner(db,a,tenant);self._service(db,tenant,service)
            db.execute("INSERT INTO source VALUES (?,?,?,?,?,?,?,?,?)",
                       (tenant,service,id,channel,name,permission_ref,a,None,"pending"))
            self._event(db,a,n,tenant,service,"source_registered",id)

    def approve_source(self,token,tenant,service,id):
        _slug(id)
        with self._tx(token) as (db,a,n):
            self._allowed(db,a,tenant,service,{"source_approver"})
            row=_one(db,"SELECT status,registered_by FROM source WHERE tenant=? AND service=? AND id=?",(tenant,service,id))
            if row[0]!="pending" or row[1]==a:
                raise PermissionError("independent approval required")
            db.execute("UPDATE source SET status='approved',approved_by=? WHERE tenant=? AND service=? AND id=?",
                       (a,tenant,service,id))
            self._event(db,a,n,tenant,service,"source_approved",id)

    def revoke_source(self,token,tenant,service,id):
        _slug(id)
        with self._tx(token) as (db,a,n):
            self._allowed(db,a,tenant,service,{"source_approver"},owner=True)
            if db.execute("UPDATE source SET status='revoked' WHERE tenant=? AND service=? AND id=? AND status!='revoked'",
                          (tenant,service,id)).rowcount!=1:
                raise ValueError("source unavailable")
            self._event(db,a,n,tenant,service,"source_revoked",id)

    def intake_readiness(self,token,tenant,service):
        with self._tx(token) as (db,a,n):
            self._owner(db,a,tenant)
            self._service(db,tenant,service)
            return self._intake_readiness(db,tenant,service)

    @staticmethod
    def _intake_readiness(db,tenant,service):
        issues=[]
        row=db.execute("SELECT payload FROM org_profile WHERE tenant=?",(tenant,)).fetchone()
        count=db.execute("SELECT count(*) FROM branch WHERE tenant=?",(tenant,)).fetchone()[0]
        cities=db.execute("SELECT count(*) FROM branch_city WHERE tenant=?",(tenant,)).fetchone()[0]
        if row is None:
            issues.append("missing_profile")
        elif json.loads(row[0])["declared_branch_count"]!=count:
            issues.append("branch_count_mismatch")
        if not count or cities!=count:
            issues.append("missing_branch_city")
        if not db.execute("SELECT 1 FROM source WHERE tenant=? AND service=? AND status='approved'",(tenant,service)).fetchone():
            issues.append("missing_approved_source")
        return dict(issues=issues,lab_ready=not issues,release_authorized=False)

    def start_pilot(self,token,tenant,service,id,days):
        _slug(id)
        if type(days) is not int or not 7<=days<=90:
            raise ValueError("invalid pilot duration")
        with self._tx(token) as (db,a,n):
            self._owner(db,a,tenant);self._service(db,tenant,service)
            if not self._intake_readiness(db,tenant,service)["lab_ready"]:
                raise PermissionError("intake readiness required")
            _one(db,"SELECT id FROM source WHERE tenant=? AND service=? AND status='approved'",(tenant,service))
            active={role:{r[0] for r in db.execute("SELECT r.principal FROM role r JOIN identity i ON i.principal=r.principal WHERE r.tenant=? AND r.service=? AND r.role=? AND r.enabled=1 AND i.enabled=1",(tenant,service,role))} for role in ("analyst","reviewer")}
            if not any(x!=y for x in active["analyst"] for y in active["reviewer"]):
                raise PermissionError("separate analyst and reviewer required")
            for (expired,) in db.execute("SELECT id FROM pilot WHERE tenant=? AND service=? AND status='active' AND end<=?",(tenant,service,n.isoformat())).fetchall():
                db.execute("UPDATE pilot SET status='closed' WHERE tenant=? AND service=? AND id=?",(tenant,service,expired))
                self._event(db,a,n,tenant,service,"pilot_expired",expired)
            db.execute("INSERT INTO pilot VALUES (?,?,?,?,?,?)",(tenant,service,id,n.isoformat(),(n+timedelta(days=days)).isoformat(),"active"))
            self._event(db,a,n,tenant,service,"pilot_started",id)

    def end_pilot(self,token,tenant,service,id):
        _slug(id)
        with self._tx(token) as (db,a,n):
            self._owner(db,a,tenant);self._service(db,tenant,service)
            if db.execute("UPDATE pilot SET status='closed' WHERE tenant=? AND service=? AND id=? AND status='active'",(tenant,service,id)).rowcount!=1:
                raise ValueError("active pilot required")
            self._event(db,a,n,tenant,service,"pilot_closed",id)

    @staticmethod
    def _active(db,tenant,service,pilot,now):
        _slug(pilot)
        row=_one(db,"SELECT start,end,status FROM pilot WHERE tenant=? AND service=? AND id=?",(tenant,service,pilot))
        if row[2]!="active" or not datetime.fromisoformat(row[0])<=now<datetime.fromisoformat(row[1]):
            raise PermissionError("active pilot required")
        return row

    def ingest(self,token,tenant,service,pilot,source,records):
        _slug(source)
        if type(records) is not tuple or not 1<=len(records)<=MAX_ROWS:
            raise ValueError("bounded synthetic batch required")
        with self._tx(token) as (db,a,n):
            self._allowed(db,a,tenant,service,{"analyst"});self._active(db,tenant,service,pilot,n)
            if not self._intake_readiness(db,tenant,service)["lab_ready"]:
                raise PermissionError("intake readiness required")
            _one(db,"SELECT id FROM source WHERE tenant=? AND service=? AND id=? AND status='approved'",(tenant,service,source))
            inserted=0
            for row in records:
                if type(row) is not dict or set(row)!={"id","author","text","synthetic"} or row["synthetic"] is not True:
                    raise ValueError("synthetic record required")
                rid=_slug(row["id"]);author=_principal(row["author"]);body=_text(row["text"],2000)
                digest=_hash([rid,author,body])
                prior=db.execute("SELECT digest,pilot FROM complaint WHERE tenant=? AND service=? AND source=? AND id=?",(tenant,service,source,rid)).fetchone()
                if prior:
                    if prior!=(digest,pilot):
                        raise ValueError("conflicting complaint")
                    continue
                if db.execute("SELECT count(*) FROM complaint WHERE tenant=? AND service=? AND pilot=?",(tenant,service,pilot)).fetchone()[0]>=500:
                    raise ValueError("pilot complaint limit")
                db.execute("INSERT INTO complaint VALUES (?,?,?,?,?,?,?,?,?)",(tenant,service,pilot,source,rid,author,body,n.isoformat(),digest))
                inserted+=1
            self._event(db,a,n,tenant,service,"complaints_ingested",str(inserted))
            return inserted

    def ingest_csv(self,token,tenant,service,pilot,source,payload):
        """Bounded synthetic CSV adapter; all writes use the existing atomic gate."""
        import csv
        import io
        if type(payload) is not bytes or not 1<=len(payload)<=1024*1024:
            raise ValueError("bounded CSV bytes required")
        try:
            reader=csv.reader(io.StringIO(payload.decode("utf-8-sig"),newline=""),strict=True)
            if next(reader,None)!=["id","author","text","synthetic"]:
                raise ValueError("invalid CSV header")
            rows=[]
            for row in reader:
                if len(row)!=4 or row[3]!="true" or len(rows)>=MAX_ROWS:
                    raise ValueError("invalid synthetic CSV row")
                rows.append(dict(id=row[0],author=row[1],text=row[2],synthetic=True))
        except (UnicodeError,csv.Error) as exc:
            raise ValueError("invalid CSV encoding or syntax") from exc
        return self.ingest(token,tenant,service,pilot,source,tuple(rows))

    def _neighbors(self,rows):
        if self._encoder is None:
            return dict(status="not_configured",count=None,dimensions=None,threshold=None)
        vectors=list(self._encoder([r["text"] for r in rows]))
        if len(vectors)!=len(rows):
            raise ValueError("invalid semantic count")
        units=[]
        for vector in vectors:
            v=tuple(float(x) for x in vector)
            norm=hypot(*v)
            if len(v)!=1024 or not norm or not isfinite(norm) or not all(isfinite(x) for x in v):
                raise ValueError("invalid semantic vector")
            units.append(tuple(x/norm for x in v))
        count=sum(sum(a*b for a,b in zip(x,y))>=.80 for i,x in enumerate(units) for y in units[i+1:])
        return dict(status="encoder_diagnostic_only",count=count,dimensions=1024,threshold=.80)

    def analyze(self,token,tenant,service,pilot,channel):
        if channel not in CHANNELS:
            raise ValueError("invalid channel")
        with self._tx(token) as (db,a,n):
            self._allowed(db,a,tenant,service,{"analyst"});_,until,_=self._active(db,tenant,service,pilot,n)
            if not self._intake_readiness(db,tenant,service)["lab_ready"]:
                raise PermissionError("intake readiness required")
            raw=db.execute("""SELECT c.source,c.id,c.author,c.text,c.stamp,c.digest
                FROM complaint c JOIN source s ON s.tenant=c.tenant AND s.service=c.service AND s.id=c.source
                WHERE c.tenant=? AND c.service=? AND c.pilot=? AND s.channel=? AND s.status='approved' AND c.stamp>=? AND c.stamp<=?
                ORDER BY c.source,c.id LIMIT ?""",(tenant,service,pilot,channel,(n-timedelta(hours=24)).isoformat(),n.isoformat(),MAX_ROWS+1)).fetchall()
            if not 1<=len(raw)<=MAX_ROWS:
                raise ValueError("bounded approved source snapshot required")
            scope=Scope(tenant,service,channel)
            rows=tuple(dict(scope=scope,tenant=tenant,is_test=True,kind="complaint",source_type=channel,
                       source_id=x[0]+":"+x[1],author_token=x[2],text=x[3],published_at=x[4]) for x in raw)
            # Unknown old individual GPT outputs remain unknown. Never make up
            # urgency/department/PR drafts; local engines are explicitly separate.
            digest=_hash([pilot,channel,[(x[0],x[1],x[5]) for x in raw],n.date().isoformat(),self._encoder is not None])
            existing=db.execute("SELECT summary FROM review_run WHERE tenant=? AND service=? AND id=?",(tenant,service,digest)).fetchone()
            if existing:
                return json.loads(existing[0])
            end=datetime.fromisoformat(until)
            result=execute_risk(a,scope,n,memberships=(Membership(a,tenant,frozenset({"analyst"}),end),),
                  grants=(ScopeGrant(a,scope,n-timedelta(seconds=1),end),),
                  read_integrated=lambda s,r:IntegrationBatch(ScopedBatch(scope,rows,()),()),
                  audit_sink=lambda e:self._event(db,a,n,tenant,service,"engine_"+e["outcome"],digest),
                  audit_key=self._key,mode="parallel_risk")
            semantic=self._neighbors(rows)
            summary=dict(run_id=digest,accepted=result["counts"]["accepted"],legacy_missing=result["counts"]["legacy_missing"],
                         local_arms=result["executed_arms"],legacy_status="awaiting_authorized_gpt_capture",candidate=result["candidate_text"],structured=result["legacy_structured"],
                         semantic=semantic,release_authorized=False,auto_alert=False)
            db.execute("INSERT INTO review_run VALUES (?,?,?,?,?,?,?)",(tenant,service,pilot,channel,digest,n.isoformat(),_canonical(summary)))
            # Each run produces explicit review candidates; semantic score alone
            # never merges complaints or creates an emergency warning.
            candidate=result["candidate_text"]
            if candidate and candidate["status"]=="review_only":
                for group in candidate["candidates"]:
                    aid=_hash([digest,group["issue"]])
                    db.execute("INSERT INTO alert VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                          (tenant,service,aid,digest,group["issue"],group["tier"],"pending",None,None,None,None))
            self._event(db,a,n,tenant,service,"review_completed",digest)
            return summary

    def record_action(self,token,tenant,service,alert,action,evidence):
        _text(action,500);_text(evidence)
        with self._tx(token) as (db,a,n):
            self._allowed(db,a,tenant,service,{"analyst"})
            row=_one(db,"SELECT status FROM alert WHERE tenant=? AND service=? AND id=?",(tenant,service,alert))
            if row[0]!="pending":raise ValueError("pending alert required")
            db.execute("UPDATE alert SET status='action_recorded',action=?,actor=? WHERE tenant=? AND service=? AND id=?",
                    (_canonical({"action":action,"evidence":evidence}),a,tenant,service,alert))
            self._event(db,a,n,tenant,service,"action_recorded",alert)

    def verify_action(self,token,tenant,service,alert,before,after,evidence):
        _text(evidence)
        if any(type(x) is not int or not 0<=x<=100000 for x in (before,after)):
            raise ValueError("invalid outcome count")
        with self._tx(token) as (db,a,n):
            self._allowed(db,a,tenant,service,{"reviewer"})
            row=_one(db,"SELECT status,actor FROM alert WHERE tenant=? AND service=? AND id=?",(tenant,service,alert))
            if row[0]!="action_recorded" or row[1]==a:
                raise PermissionError("separate review required")
            data=dict(before=before,after=after,observed_change=after-before,evidence=evidence,causal_effect_established=False)
            db.execute("UPDATE alert SET status='reviewed',result=?,reviewer=? WHERE tenant=? AND service=? AND id=?",
                    (_canonical(data),a,tenant,service,alert))
            self._event(db,a,n,tenant,service,"outcome_reviewed",alert)

    def structure(self,token,tenant):
        with self._tx(token) as (db,a,n):
            self._owner(db,a,tenant)
            return dict(branches=db.execute("SELECT id,name FROM branch WHERE tenant=? ORDER BY id",(tenant,)).fetchall(),
                        departments=db.execute("SELECT id,branch,name FROM department WHERE tenant=? ORDER BY id",(tenant,)).fetchall(),
                        services=db.execute("SELECT id,department,name FROM service WHERE tenant=? ORDER BY id",(tenant,)).fetchall())

    def report(self,token,tenant,service):
        with self._tx(token) as (db,a,n):
            self._allowed(db,a,tenant,service,ROLES,owner=True)
            sources=db.execute("SELECT id,name,channel,status,permission_ref FROM source WHERE tenant=? AND service=? ORDER BY id",(tenant,service)).fetchall()
            if a!=_one(db,"SELECT owner FROM org WHERE tenant=?",(tenant,))[0] and not db.execute("SELECT 1 FROM role WHERE tenant=? AND service=? AND principal=? AND enabled=1 AND role IN ('analyst','reviewer','viewer')",(tenant,service,a)).fetchone():
                return dict(synthetic=True,sources=sources,pilots=[],alerts=[],runs=[],pending=0,reviewed=0,release_authorized=False)
            pilots=db.execute("SELECT id,start,end,status FROM pilot WHERE tenant=? AND service=? ORDER BY start",(tenant,service)).fetchall()
            alerts=db.execute("SELECT id,issue,tier,status,action,result FROM alert WHERE tenant=? AND service=? ORDER BY id",(tenant,service)).fetchall()
            runs=db.execute("SELECT summary FROM review_run WHERE tenant=? AND service=? ORDER BY stamp",(tenant,service)).fetchall()
            roles=db.execute("SELECT principal,role,enabled FROM role WHERE tenant=? AND service=? ORDER BY principal,role",(tenant,service)).fetchall() if a==_one(db,"SELECT owner FROM org WHERE tenant=?",(tenant,))[0] else []
            return dict(synthetic=True,sources=sources,roles=roles,pilots=pilots,alerts=alerts,runs=[json.loads(x[0]) for x in runs],
                        pending=sum(x[3]!="reviewed" for x in alerts),reviewed=sum(x[3]=="reviewed" for x in alerts),
                        release_authorized=False)

