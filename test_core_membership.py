import unittest
from datetime import datetime, timezone, timedelta
from dataclasses import replace
from quality_lab.core_membership import Membership, resolve
from quality_lab.core_access import run_authorized

class MembershipTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime.now(timezone.utc)
        self.member=Membership('alice','a',frozenset({'analyst'}),self.now+timedelta(hours=1))
    def test_valid(self):
        self.assertEqual(resolve([self.member],'alice','a',self.now),{'analyst'})
    def test_expired(self):
        self.assertFalse(resolve([replace(self.member,expires_at=self.now)],'alice','a',self.now))
    def test_revoked(self):
        self.assertFalse(resolve([replace(self.member,revoked=True)],'alice','a',self.now))
    def test_ambiguous(self):
        self.assertFalse(resolve([self.member,self.member],'alice','a',self.now))
    def test_naive_time(self):
        self.assertFalse(resolve([self.member],'alice','a',self.now.replace(tzinfo=None)))
    def test_integration_revocation(self):
        records=[self.member]
        lookup=lambda p,t: resolve(records,p,t,self.now)
        self.assertTrue(run_authorized('alice','a',lookup,[],[],self.now)['synthetic'])
        records[0]=replace(self.member,revoked=True)
        with self.assertRaises(PermissionError):
            run_authorized('alice','a',lookup,[],[],self.now)
