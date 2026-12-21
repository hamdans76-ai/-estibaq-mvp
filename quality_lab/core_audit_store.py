"""Lab persistence. External checkpoint and key must be trusted."""
import sqlite3
import json
from quality_lab.core_audit_chain import AuditChain

class AuditStore:
    def __init__(self,path,key):
        self.key=key
        AuditChain(key)
        self.path=path
        with sqlite3.connect(path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS audit (seq INTEGER PRIMARY KEY, entry TEXT NOT NULL)')
    def _load(self,db):
        chain=AuditChain(self.key)
        chain.entries=[json.loads(row[0]) for row in db.execute('SELECT entry FROM audit ORDER BY seq')]
        return chain
    def append(self,event,checkpoint):
        with sqlite3.connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            chain=self._load(db)
            if not chain.verify(checkpoint):
                raise ValueError('audit checkpoint mismatch')
            chain.append(event)
            entry=chain.entries[-1]
            db.execute('INSERT INTO audit(seq,entry) VALUES (?,?)',(entry['seq'],json.dumps(entry,allow_nan=False)))
            return chain.checkpoint()
    def verify(self,checkpoint):
        try:
            with sqlite3.connect(self.path) as db:
                return self._load(db).verify(checkpoint)
        except (ValueError,TypeError,sqlite3.DatabaseError):
            return False
