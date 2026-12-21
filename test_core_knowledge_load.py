import unittest
from quality_lab.core_knowledge import Document
from quality_lab.core_semantic import retrieve_semantic
class KnowledgeLoadTests(unittest.TestCase):
    def test_foreign_documents_never_encoded(self):
        docs=[Document('foreign',str(i),'private',frozenset({'analyst'})) for i in range(10000)]
        docs += [Document('demo','restricted','secret',frozenset({'admin'})),Document('demo','allowed','public',frozenset({'analyst'}))]
        def encode(texts):
            self.assertEqual(list(texts),['query','public'])
            return [[1.,0.],[1.,0.]]
        result=retrieve_semantic(docs,'query','demo',{'analyst'},encode)
        self.assertEqual([r['source'] for r in result],['allowed'])
