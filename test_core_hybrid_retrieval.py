import unittest
from quality_lab.core_knowledge import Document
from quality_lab.core_hybrid_retrieval import search

class HybridRetrievalTests(unittest.TestCase):
    def test_fusion_and_isolation(self):
        docs=[Document('a','both','refund',frozenset({'analyst'})),Document('a','dense','money',frozenset({'analyst'})),Document('b','foreign','refund',frozenset({'analyst'}))]
        def encode(texts):
            self.assertEqual(texts,['refund','refund','money'])
            return [[1,0],[1,0],[1,1]]
        hits=search(docs,'refund','a',{'analyst'},encode)
        self.assertEqual([h['source'] for h in hits],['both','dense'])
    def test_invalid_role(self):
        self.assertEqual(search([],'q','a','analyst',lambda _:self.fail('called')),[])
    def test_limit(self):
        self.assertEqual(search([],'q','a',{'analyst'},lambda _:self.fail('called'),0),[])
