"""Read-only, local synthetic institutional directory and exact scope grants.

An independently trusted lab operator provisions/changes this SQLite DB. The
requester cannot select a DB, assign roles, modify membership or grant access.
No restored historical directory may replace the current authorization source.
"""
from contextlib import closing, contextmanager
from datetime import datetime
import json
from pathlib import Path
import sqlite3

from quality_lab.core_institutional_auth import Identity,IdentitySnapshot,valid_id,MAX_IDENTITIES
from quality_lab.core_membership import Membership
from quality_lab.core_scoped_pipeline import ScopeGrant,ROLES,_scope
from quality_lab.service_quality import Scope

DIRECTORY_SCHEMA="""
CREATE TABLE identity (
    subject TEXT PRIMARY KEY, principal TEXT UNIQUE NOT NULL,
    enabled INTEGER NOT NULL CHECK(enabled IN (0,1))
);
CREATE TABLE revoked_token (jti TEXT PRIMARY KEY);
CREATE TABLE membership (
    principal TEXT NOT NULL, tenant TEXT NOT NULL, roles TEXT NOT NULL,
    expires_at TEXT NOT NULL, revoked INTEGER NOT NULL CHECK(revoked IN (0,1)),
    PRIMARY KEY(principal,tenant)
);
CREATE TABLE scope_grant (
    principal TEXT NOT NULL, tenant TEXT NOT NULL, service TEXT NOT NULL, channel TEXT NOT NULL,
    not_before TEXT NOT NULL, expires_at TEXT NOT NULL, revoked INTEGER NOT NULL CHECK(revoked IN (0,1)),
    PRIMARY KEY(principal,tenant,service,channel)
);
"""


def _time(value):
    if type(value) is not str or len(value)>64:
        raise ValueError("invalid directory time")
    d=datetime.fromisoformat(value)
    if d.utcoffset() is None:
        raise ValueError("invalid directory time")
    return d


def _flag(value):
    if type(value) is not int or value not in (0,1):
        raise ValueError("invalid directory flag")
    return bool(value)


def _principal(value):
    return valid_id(value) and value.startswith("synthetic-")


class SQLiteInstitutionalDirectory:
    def __init__(self,path):
        p=Path(path).resolve(strict=True)
        if not p.is_file():
            raise ValueError("invalid trusted directory path")
        self._uri=p.as_uri()+"?mode=ro"

    @contextmanager
    def _read(self):
        with closing(sqlite3.connect(self._uri,uri=True,timeout=2)) as db,db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            yield db

    @staticmethod
    def _bounded(rows):
        if len(rows)>MAX_IDENTITIES:
            raise ValueError("directory exceeds bound")
        return rows

    def identity(self):
        with self._read() as db:
            rows=self._bounded(db.execute("SELECT subject,principal,enabled FROM identity LIMIT ?",
                                          (MAX_IDENTITIES+1,)).fetchall())
            revoked=self._bounded(db.execute("SELECT jti FROM revoked_token LIMIT ?",
                                             (MAX_IDENTITIES+1,)).fetchall())
        return IdentitySnapshot(tuple(Identity(s,p,_flag(v)) for s,p,v in rows),
                                tuple(j for (j,) in revoked))

    def authorization(self):
        with self._read() as db:
            members=self._bounded(db.execute(
                "SELECT principal,tenant,roles,expires_at,revoked FROM membership LIMIT ?",
                (MAX_IDENTITIES+1,)).fetchall())
            grants=self._bounded(db.execute(
                "SELECT principal,tenant,service,channel,not_before,expires_at,revoked FROM scope_grant LIMIT ?",
                (MAX_IDENTITIES+1,)).fetchall())
        out_members=[]
        for p,t,raw,expiry,revoked in members:
            if not _principal(p) or not valid_id(t) or not t.startswith("pilot-demo-") or type(raw) is not str or len(raw)>256:
                raise ValueError("invalid membership")
            roles=json.loads(raw)
            if (type(roles) is not list or not roles or any(type(r) is not str or r not in ROLES for r in roles)
                    or len(set(roles))!=len(roles)):
                raise ValueError("invalid directory roles")
            out_members.append(Membership(p,t,frozenset(roles),_time(expiry),_flag(revoked)))
        out_grants=[]
        for p,t,s,c,start,end,revoked in grants:
            scope=Scope(t,s,c)
            if not _principal(p) or not _scope(scope):
                raise ValueError("invalid directory scope")
            before,expires=_time(start),_time(end)
            if before>=expires:
                raise ValueError("invalid directory grant time")
            out_grants.append(ScopeGrant(p,scope,before,expires,_flag(revoked)))
        return tuple(out_members),tuple(out_grants)
