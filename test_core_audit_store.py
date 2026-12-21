import unittest
import tempfile
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from quality_lab.core_audit_store import AuditStore
from quality_lab.core_access_audit import audited_run

class AuditStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'audit.db'
        self.key=b'k'*32
        self.store=AuditStore(self.path,self.key)
        self.empty=(0,'0'*64)
    def test_restart(self):
        cp=self.store.append({'outcome':'denied'},self.empty)
        self.assertTrue(AuditStore(self.path,self.key).verify(cp))
    def test_stale_checkpoint(self):
        self.store.append({'outcome':'denied'},self.empty)
        with self.assertRaises(ValueError):
            self.store.append({'outcome':'completed'},self.empty)
    def test_deleted_entry(self):
        cp=self.store.append({'outcome':'denied'},self.empty)
        with sqlite3.connect(self.path) as db:
            db.execute('DELETE FROM audit')
        self.assertFalse(self.store.verify(cp))
        with self.assertRaises(ValueError):
            self.store.append({'outcome':'completed'},cp)
    def test_pipeline_integration(self):
        cp=[self.empty]
        def sink(event):
            cp[0]=self.store.append(event,cp[0])
        result=audited_run('alice','a',lambda p,t:{'analyst'},[],[],datetime.now(timezone.utc),audit_sink=sink,audit_key=b'x'*32)
        self.assertTrue(result['synthetic'])
        self.assertTrue(self.store.verify(cp[0]))
