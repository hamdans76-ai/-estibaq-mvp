"""Offline recovery of synthetic institutional data, not a production backup service.

Only trusted operators run these methods with services stopped. The encrypted
feed backup never contains live identity privileges. Rebuild a lost directory
only from a separately retained *current* authority checkpoint, not a feed
backup or the last convenient directory backup. The operator must retain the
latest generation and exact ciphertext pin independently of the archive.
"""
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
import hashlib
import hmac
import json
import os
from pathlib import Path
from secrets import token_bytes
import sqlite3
import tempfile

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from quality_lab.core_alert_review import MAX_ROWS
from quality_lab.core_institutional_auth import MAX_IDENTITIES, valid_id
from quality_lab.core_institutional_directory import DIRECTORY_SCHEMA, SQLiteInstitutionalDirectory
from quality_lab.core_review_policy_store import _atomic_write, _canonical, _hex, _read_regular
from quality_lab.core_scoped_feed import SCHEMA, MAX_PAYLOAD, SQLiteScopedFeed
from quality_lab.core_scoped_pipeline import MAX_DOCUMENTS, ROLES, Scope, _scope, _validate_batch

MAX_ARCHIVE=8*1024*1024
MAX_SCOPES=16
MAGIC=b"ESTIBAQ-LAB-RECOVERY-1\x00"
FEED="synthetic-feed"
AUTHORITY="current-authority"
DIR_TABLES=(
    ("identity", "subject,principal,enabled", "subject", 3),
    ("revoked_token", "jti", "jti", 1),
    ("membership", "principal,tenant,roles,expires_at,revoked", "principal,tenant", 5),
    ("scope_grant", "principal,tenant,service,channel,not_before,expires_at,revoked",
     "principal,tenant,service,channel", 7),
)
# Explicit static statements, never derived from archive or client fields.
DIR_READS=(
    "SELECT subject,principal,enabled FROM identity ORDER BY subject LIMIT ?",
    "SELECT jti FROM revoked_token ORDER BY jti LIMIT ?",
    "SELECT principal,tenant,roles,expires_at,revoked FROM membership ORDER BY principal,tenant LIMIT ?",
    "SELECT principal,tenant,service,channel,not_before,expires_at,revoked FROM scope_grant ORDER BY principal,tenant,service,channel LIMIT ?",
)
DIR_INSERTS=(
    "INSERT INTO identity VALUES (?,?,?)",
    "INSERT INTO revoked_token VALUES (?)",
    "INSERT INTO membership VALUES (?,?,?,?,?)",
    "INSERT INTO scope_grant VALUES (?,?,?,?,?,?,?)",
)


@dataclass(frozen=True)
class Checkpoint:
    generation: int
    pin: str


def _path(value):
    p=Path(value)
    parent=p.parent.resolve(strict=True)
    if not parent.is_dir() or p.name in ("", ".", ".."):
        raise ValueError("invalid trusted path")
    return parent/p.name


def _manifest(scopes):
    if (type(scopes) is not tuple or not 1<=len(scopes)<=MAX_SCOPES
            or any(not _scope(s) for s in scopes)):
        raise ValueError("invalid synthetic scope manifest")
    manifest=sorted([s.tenant,s.service,s.channel] for s in scopes)
    if len({tuple(s) for s in manifest})!=len(manifest):
        raise ValueError("duplicate scope")
    return manifest


def _aad(purpose, deployment, scopes, generation):
    if (purpose not in (FEED,AUTHORITY) or not valid_id(deployment)
            or not deployment.startswith("synthetic-") or type(generation) is not int
            or not 1<=generation<=10**9):
        raise ValueError("invalid trusted recovery context")
    return _canonical([purpose,deployment,_manifest(scopes),generation])


def _key(key):
    if type(key) is not bytes or len(key)!=32:
        raise ValueError("independent AES-256 recovery key required")
    return AESGCM(key)


def _seal(path,body,*,purpose,deployment,scopes,generation,key):
    aad=_aad(purpose,deployment,scopes,generation)
    raw=_canonical(body)
    if len(raw)>MAX_ARCHIVE:
        raise ValueError("recovery archive too large")
    nonce=token_bytes(12)
    blob=MAGIC+nonce+_key(key).encrypt(nonce,raw,aad)
    _atomic_write(_path(path),blob,True)
    return Checkpoint(generation,hashlib.sha256(blob).hexdigest())


def _open(path,*,purpose,deployment,scopes,checkpoint,key):
    if type(checkpoint) is not Checkpoint or not _hex(checkpoint.pin):
        raise ValueError("independent current checkpoint required")
    aad=_aad(purpose,deployment,scopes,checkpoint.generation)
    blob=_read_regular(_path(path),MAX_ARCHIVE+len(MAGIC)+28)
    if (not hmac.compare_digest(hashlib.sha256(blob).hexdigest(),checkpoint.pin)
            or not blob.startswith(MAGIC) or len(blob)<len(MAGIC)+28):
        raise ValueError("recovery checkpoint mismatch")
    start=len(MAGIC)
    plain=_key(key).decrypt(blob[start:start+12],blob[start+12:],aad)
    obj=json.loads(plain)
    if _canonical(obj)!=plain or type(obj) is not dict:
        raise ValueError("invalid authenticated recovery data")
    return obj


def _read_db(path):
    p=_path(path)
    if p.is_symlink() or not p.is_file():
        raise ValueError("invalid trusted source")
    db=sqlite3.connect(p.as_uri()+"?mode=ro",uri=True,timeout=2)
    db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,MAX_PAYLOAD+16384)
    return db


def _read_feed(path,scopes,now):
    if not isinstance(now,datetime) or now.utcoffset() is None:
        raise ValueError("trusted clock required")
    # One read snapshot for every scope, including both SQL tables.
    result={"complaint":[],"knowledge":[]}
    size=0
    with closing(_read_db(path)) as db,db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        for t,s,c in _manifest(scopes):
            rows=db.execute("""SELECT CASE WHEN length(payload)<=? THEN payload ELSE NULL END
                FROM complaint WHERE tenant=? AND service=? AND channel=? AND synthetic=1
                ORDER BY rowid LIMIT ?""",(MAX_PAYLOAD,t,s,c,MAX_ROWS+1))
            docs=db.execute("""SELECT CASE WHEN length(source)<=200 THEN source ELSE NULL END,
                CASE WHEN length(text)<=8000 THEN text ELSE NULL END,analyst,viewer,model_reviewer
                FROM knowledge WHERE tenant=? AND service=? AND channel=? AND synthetic=1
                ORDER BY rowid LIMIT ?""",(t,s,c,MAX_DOCUMENTS+1))
            for index,(payload,) in enumerate(rows):
                if index>=MAX_ROWS:
                    raise ValueError("recovery source limit")
                if type(payload) is not str or len(payload.encode())>MAX_PAYLOAD:
                    raise ValueError("invalid recovery source")
                size+=len(payload.encode())
                if size>MAX_ARCHIVE:
                    raise ValueError("recovery source too large")
                result["complaint"].append([t,s,c,1,payload])
            for index,(source,body,*flags) in enumerate(docs):
                if index>=MAX_DOCUMENTS:
                    raise ValueError("recovery knowledge limit")
                if (type(source) is not str or type(body) is not str or not flags
                        or any(type(f) is not int or f not in (0,1) for f in flags) or not any(flags)):
                    raise ValueError("invalid recovery knowledge")
                size+=len(source.encode())+len(body.encode())
                if size>MAX_ARCHIVE:
                    raise ValueError("recovery source too large")
                result["knowledge"].append([t,s,c,1,source,body,*flags])
    return result


def _stage(target,body,*,purpose,scopes,now,publish):
    """Build a new private DB from static schema, validate, never overwrite."""
    target=_path(target)
    if any(os.path.lexists(str(target)+suffix) for suffix in ("","-wal","-shm","-journal")):
        raise ValueError("target must be absent (including SQLite sidecars)")
    fd,name=tempfile.mkstemp(prefix=".recovery-",dir=target.parent)
    os.close(fd)
    stage=Path(name)
    try:
        with closing(sqlite3.connect(stage)) as db,db:
            if purpose==FEED:
                if set(body)!={"complaint","knowledge"}:
                    raise ValueError("invalid feed recovery")
                allowed={tuple(s) for s in _manifest(scopes)}
                for key,n in (("complaint",5),("knowledge",9)):
                    if type(body[key]) is not list or any(
                            type(r) is not list or len(r)!=n or tuple(r[:3]) not in allowed
                            or type(r[3]) is not int or r[3]!=1 for r in body[key]):
                        raise ValueError("invalid feed recovery rows")
                db.executescript(SCHEMA)
                db.executemany("INSERT INTO complaint VALUES (?,?,?,?,?)",body["complaint"])
                db.executemany("INSERT INTO knowledge VALUES (?,?,?,?,?,?,?,?,?)",body["knowledge"])
            else:
                if set(body)!={t[0] for t in DIR_TABLES}:
                    raise ValueError("invalid current authority")
                db.executescript(DIRECTORY_SCHEMA)
                for (table,_,_,width),statement in zip(DIR_TABLES,DIR_INSERTS):
                    rows=body[table]
                    if (type(rows) is not list or len(rows)>MAX_IDENTITIES
                            or any(type(r) is not list or len(r)!=width for r in rows)):
                        raise ValueError("invalid current authority rows")
                    db.executemany(statement,rows)
            if db.execute("PRAGMA integrity_check").fetchall()!=[("ok",)]:
                raise ValueError("invalid recovered database")
        if purpose==FEED:
            feed=SQLiteScopedFeed(stage)
            for scope in scopes:
                _validate_batch(feed(scope,ROLES),scope,ROLES,now,None)
        else:
            directory=SQLiteInstitutionalDirectory(stage)
            identity=directory.identity()
            members,grants=directory.authorization()
            principals={i.principal for i in identity.identities}
            tenants={s.tenant for s in scopes}
            scopeset=set(scopes)
            if (any(not valid_id(i.subject) or not valid_id(i.principal)
                    or not i.principal.startswith("synthetic-") for i in identity.identities)
                    or any(not valid_id(j) for j in identity.revoked_jtis)
                    or any(m.principal not in principals or m.tenant not in tenants for m in members)
                    or any(g.principal not in principals or g.scope not in scopeset for g in grants)):
                raise ValueError("authority outside approved manifest")
        if publish:
            with stage.open("rb") as f:
                os.fsync(f.fileno())
            if any(os.path.lexists(str(target)+s) for s in ("-wal","-shm","-journal")):
                raise ValueError("unexpected database sidecar")
            os.link(stage,target)
            dfd=os.open(target.parent,os.O_RDONLY|os.O_DIRECTORY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
    finally:
        stage.unlink(missing_ok=True)


def snapshot_feed(source,archive,*,deployment,scopes,generation,key,now):
    """Exact synthetic-scope logical backup; non-test and unselected rows excluded."""
    body=_read_feed(source,scopes,now)
    # Validate a separately staged copy before sealing. No live DB changes.
    if len(_canonical(body))>MAX_ARCHIVE:
        raise ValueError("recovery source too large")
    _stage(archive,body,purpose=FEED,scopes=scopes,now=now,publish=False)
    return _seal(archive,body,purpose=FEED,deployment=deployment,scopes=scopes,generation=generation,key=key)


def checkpoint_current_authority(authority,archive,*,deployment,scopes,generation,key):
    """Capture the current, independently controlled synthetic authorization state.

    The caller must advance and retain the authoritative checkpoint after every
    membership, revocation or permission change before allowing a later restore.
    It must not treat an arbitrary historical archive as current.
    """
    body={}
    with closing(_read_db(authority)) as db,db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        for (table,_,_,_),statement in zip(DIR_TABLES,DIR_READS):
            rows=db.execute(statement,(MAX_IDENTITIES+1,)).fetchall()
            if len(rows)>MAX_IDENTITIES:
                raise ValueError("current authority too large")
            body[table]=[list(r) for r in rows]
    if len(_canonical(body))>MAX_ARCHIVE:
        raise ValueError("current authority too large")
    _stage(archive,body,purpose=AUTHORITY,scopes=scopes,now=None,publish=False)
    return _seal(archive,body,purpose=AUTHORITY,deployment=deployment,scopes=scopes,generation=generation,key=key)


def restore_feed(archive,target,*,deployment,scopes,checkpoint,key,now):
    body=_open(archive,purpose=FEED,deployment=deployment,scopes=scopes,checkpoint=checkpoint,key=key)
    _stage(target,body,purpose=FEED,scopes=scopes,now=now,publish=True)


def rebuild_directory(archive,target,*,deployment,scopes,current_checkpoint,key):
    """Offline ONLY; separate current pin required, never auto-select old backup."""
    body=_open(archive,purpose=AUTHORITY,deployment=deployment,scopes=scopes,
               checkpoint=current_checkpoint,key=key)
    _stage(target,body,purpose=AUTHORITY,scopes=scopes,now=None,publish=True)
