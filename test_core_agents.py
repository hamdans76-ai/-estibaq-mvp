import unittest
from datetime import datetime, timezone
from quality_lab.core_agents import propose

class AgentTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026,12,21,tzinfo=timezone.utc)
        self.rows = [dict(tenant='a',is_test=True,source_type='support',source_id=str(i),author_token=str(i),category='delivery',sentiment='negative',published_at=self.now.isoformat()) for i in range(5)]
    def test_review_only(self):
        self.assertEqual(propose(self.rows,'a',{'analyst'},self.now)[0]['status'],'pending_human_review')
    def test_denied(self):
        self.assertEqual(propose(self.rows,'a',{'viewer'},self.now),[])
    def test_scope(self):
        self.assertEqual(propose(self.rows,'b',{'analyst'},self.now),[])
    def test_role_string(self):
        self.assertEqual(propose(self.rows,'a','analyst',self.now),[])
