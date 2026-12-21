import unittest
from datetime import datetime, timezone
from quality_lab.core_access import run_authorized

class AccessTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime.now(timezone.utc)
        self.lookup=lambda principal,tenant: {('alice','a'):{'analyst'},('bob','b'):{'viewer'}}.get((principal,tenant),set())
    def test_authorized(self):
        result=run_authorized('alice','a',self.lookup,[],[],self.now)
        self.assertTrue(result['synthetic'])
    def test_foreign_and_viewer_denied(self):
        for principal,tenant in [('alice','b'),('bob','b'),('unknown','a')]:
            with self.assertRaises(PermissionError):
                run_authorized(principal,tenant,self.lookup,[],[],self.now)
    def test_invalid_identity(self):
        with self.assertRaises(PermissionError):
            run_authorized('','a',self.lookup,[],[],self.now)
    def test_role_override_rejected(self):
        with self.assertRaises(TypeError):
            run_authorized('alice','a',self.lookup,[],[],self.now,roles={'admin'})
