import unittest
from datetime import datetime, timezone, date
from quality_lab.core_pipeline import run
from quality_lab.core_knowledge import Document
from quality_lab.service_quality import Scope, Snapshot

class PipelineSecurityTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,21,tzinfo=timezone.utc)
        self.row=dict(tenant='a',is_test=True,source_type='support',source_id='1',text='ماني راضي')
    def test_live_excluded(self):
        r=run([dict(self.row,is_test=False)],[],'a',{'analyst'},self.now)
        self.assertEqual(r['nlp'],[])
        self.assertEqual(r['risk']['accepted'],0)
    def test_conflict_quarantine(self):
        r=run([self.row,dict(self.row,text='different')],[],'a',{'analyst'},self.now)
        self.assertEqual(r['nlp'],[])
        self.assertEqual(len(r['intake']['conflicts']),1)
    def test_private_document(self):
        doc=Document('a','private','secret',frozenset({'admin'}))
        r=run([],[doc],'a',{'analyst'},self.now,'secret')
        self.assertEqual(r['knowledge'],[])
    def test_foreign_snapshot(self):
        s=Snapshot(Scope('b','service','support'),date(2026,1,1),date(2026,2,1),{},False)
        with self.assertRaises(PermissionError):
            run([],[],'a',{'analyst'},self.now,snapshot=s)
    def test_live_snapshot(self):
        s=Snapshot(Scope('a','service','support'),date(2026,1,1),date(2026,2,1),{},False,False)
        with self.assertRaises(ValueError):
            run([],[],'a',{'analyst'},self.now,snapshot=s)
