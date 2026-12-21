import unittest
from datetime import datetime, timezone
from quality_lab.core_pipeline import run
from quality_lab.core_knowledge import Document
class PipelineHybridTests(unittest.TestCase):
    def test_hybrid(self):
        docs=[Document('a','policy','استرداد المبلغ',frozenset({'analyst'})),Document('b','foreign','secret',frozenset({'analyst'}))]
        def encoder(texts):
            self.assertEqual(texts,['فلوسي','استرداد المبلغ'])
            return [[1,0],[1,0]]
        r=run([],docs,'a',{'analyst'},datetime.now(timezone.utc),'فلوسي',encoder=encoder)
        self.assertEqual(r['knowledge_mode'],'hybrid_experimental')
        self.assertEqual([h['source'] for h in r['knowledge']],['policy'])
    def test_default(self):
        r=run([],[],'a',{'analyst'},datetime.now(timezone.utc))
        self.assertEqual(r['knowledge_mode'],'lexical')
