"""Read-only SQLite synthetic complaint/knowledge provider.

The lab owner provisions the database separately with SCHEMA. SQL predicates
select exact scope, test rows and document roles before deserializing or
passing any text to the engine. No global counts or request-selected DB paths.
One SQLite read transaction snapshots both source collections.
"""
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from quality_lab.core_alert_review import MAX_ROWS
from quality_lab.core_knowledge import Document
from quality_lab.core_scoped_pipeline import MAX_DOCUMENTS, ROLES, ScopedBatch, ScopedDocument, _scope

SCHEMA = """
CREATE TABLE complaint (
    tenant TEXT NOT NULL, service TEXT NOT NULL, channel TEXT NOT NULL,
    synthetic INTEGER NOT NULL CHECK(synthetic IN (0,1)), payload TEXT NOT NULL
);
CREATE INDEX complaint_scope ON complaint(tenant,service,channel,synthetic);
CREATE TABLE knowledge (
    tenant TEXT NOT NULL, service TEXT NOT NULL, channel TEXT NOT NULL,
    synthetic INTEGER NOT NULL CHECK(synthetic IN (0,1)), source TEXT NOT NULL,
    text TEXT NOT NULL, analyst INTEGER NOT NULL CHECK(analyst IN (0,1)),
    viewer INTEGER NOT NULL CHECK(viewer IN (0,1)), model_reviewer INTEGER NOT NULL CHECK(model_reviewer IN (0,1))
);
CREATE INDEX knowledge_scope ON knowledge(tenant,service,channel,synthetic);
"""
MAX_PAYLOAD = 50000


class SQLiteScopedFeed:
    def __init__(self,path):
        # Resolve a trusted local fixture path at construction; no request path.
        self._uri=Path(path).resolve(strict=True).as_uri()+"?mode=ro"

    def __call__(self,scope,roles):
        if not _scope(scope) or type(roles) is not frozenset or not roles<=ROLES or "analyst" not in roles:
            raise PermissionError("scoped feed denied")
        keys=(scope.tenant,scope.service,scope.channel)
        with closing(sqlite3.connect(self._uri,uri=True,timeout=2)) as db, db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            raw=db.execute("""SELECT CASE WHEN length(payload)<=? THEN payload ELSE NULL END
                FROM complaint WHERE tenant=? AND service=? AND channel=? AND synthetic=1
                ORDER BY rowid LIMIT ?""",(MAX_PAYLOAD,*keys,MAX_ROWS+1)).fetchall()
            knowledge=db.execute("""SELECT source,CASE WHEN length(text)<=8000 THEN text ELSE NULL END,
                    analyst,viewer,model_reviewer FROM knowledge
                WHERE tenant=? AND service=? AND channel=? AND synthetic=1
                AND ((analyst=1 AND ?=1) OR (viewer=1 AND ?=1) OR (model_reviewer=1 AND ?=1))
                ORDER BY rowid LIMIT ?""",(*keys,*(int(r in roles) for r in ("analyst","viewer","model_reviewer")),
                                          MAX_DOCUMENTS+1)).fetchall()
        if len(raw)>MAX_ROWS or len(knowledge)>MAX_DOCUMENTS:
            raise ValueError("scoped source limit exceeded")
        rows=[]
        for (payload,) in raw:
            if type(payload) is not str or len(payload.encode())>MAX_PAYLOAD:
                raise ValueError("invalid scoped payload")
            obj=json.loads(payload)
            if type(obj) is not dict or "scope" in obj:
                raise ValueError("invalid scoped payload")
            # Scope comes from the indexed relation, not a user JSON field.
            rows.append(dict(obj,scope=scope))
        docs=tuple(ScopedDocument(scope,Document(scope.tenant,source,text,
                   frozenset(r for r,flag in zip(("analyst","viewer","model_reviewer"),flags) if flag==1)))
                   for source,text,*flags in knowledge)
        return ScopedBatch(scope,tuple(rows),docs)
