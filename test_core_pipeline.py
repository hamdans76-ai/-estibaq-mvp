import unittest
from datetime import datetime, timezone
from quality_lab.core_pipeline import run
from quality_lab.core_knowledge import Document

class PipelineTests(unittest.TestCase):
    def test_scope_and_dedup(self):
        now=datetime(2026,12,21,tzinfo=timezone.utc)
        row=dict(tenant='a',is_test=True,source_type='support',source_id='1',text='ماني راضي')
        docs=[Document('b','secret','طلب',frozenset({'analyst'}))]
        r=run([row,row,dict(row,tenant='b')],docs,'a',{'analyst'},now,'طلب')
        self.assertEqual(r['intake']['duplicates'],1)
        self.assertEqual(r['nlp'][0]['sentiment'],'negative')
        self.assertEqual(r['knowledge'],[])
        self.assertIsNone(r['quality'])
    def test_denied(self):
        with self.assertRaises(PermissionError):
            run([],[],'a',{'viewer'},datetime.now(timezone.utc))
