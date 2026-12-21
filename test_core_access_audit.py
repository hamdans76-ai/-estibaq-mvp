import unittest
from datetime import datetime, timezone
from quality_lab.core_access_audit import audited_run

class AccessAuditTests(unittest.TestCase):
    def setUp(self):
        self.events=[]
        self.now=datetime.now(timezone.utc)
        self.key=b'x'*32
    def invoke(self,roles,**kwargs):
        return audited_run('alice','tenant-a',lambda p,t:roles,[],[],self.now,audit_sink=self.events.append,audit_key=self.key,**kwargs)
    def test_success_privacy(self):
        self.assertTrue(self.invoke({'analyst'},query='private complaint')['synthetic'])
        self.assertEqual(self.events[0]['outcome'],'completed')
        self.assertNotIn('alice',str(self.events))
        self.assertNotIn('tenant-a',str(self.events))
        self.assertNotIn('private complaint',str(self.events))
    def test_denied(self):
        with self.assertRaises(PermissionError):
            self.invoke({'viewer'})
        self.assertEqual(self.events[0]['outcome'],'denied')
    def test_error(self):
        with self.assertRaises(TypeError):
            self.invoke({'analyst'},unexpected_option=True)
        self.assertEqual(self.events[0]['outcome'],'error')
    def test_invalid_key(self):
        self.key=b'x'
        with self.assertRaises(ValueError):
            self.invoke({'analyst'})
        self.assertEqual(self.events,[])
    def test_sink_failure(self):
        def fail(event):
            raise OSError('audit unavailable')
        with self.assertRaises(OSError):
            audited_run('alice','tenant-a',lambda p,t:{'analyst'},[],[],self.now,audit_sink=fail,audit_key=self.key)
