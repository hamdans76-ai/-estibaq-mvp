"""Local lab persistence only; caller roles are not authenticated."""
import sqlite3,json
from quality_lab.connect_org_profile import profile

class ProfileStore:
    def __init__(self,path):
        self.path=path
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE IF NOT EXISTS org_profiles (tenant TEXT PRIMARY KEY, payload TEXT NOT NULL)")
    def save(self,data,*,tenant,roles):
        if data.get("tenant")!=tenant or data.get("synthetic") is not True:
            raise PermissionError("scope denied")
        validated=profile(data["name"],data["country"],data["sector"],data["declared_branch_count"],tenant=tenant,roles=roles)
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO org_profiles VALUES (?,?) ON CONFLICT(tenant) DO UPDATE SET payload=excluded.payload",(tenant,json.dumps(validated,ensure_ascii=False)))
    def load(self,*,tenant,roles):
        if not isinstance(tenant,str) or not tenant.strip() or not isinstance(roles,(set,frozenset)) or "owner" not in roles:
            raise PermissionError("scope denied")
        with sqlite3.connect(self.path) as db:
            row=db.execute("SELECT payload FROM org_profiles WHERE tenant=?",(tenant,)).fetchone()
        return json.loads(row[0]) if row else None
