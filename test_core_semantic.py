import unittest
from quality_lab.core_knowledge import Document
from quality_lab.core_semantic import retrieve_semantic

class SemanticTests(unittest.TestCase):
    def test_acl_before_encoding(self):
        docs=[Document('a','ok','policy',frozenset({'analyst'})),Document('b','foreign','secret',frozenset({'analyst'})),Document('a','private','private',frozenset({'admin'})),Document('a','live','live',frozenset({'analyst'}),False)]
        def encode(texts):
            self.assertEqual(texts,['query','policy'])
            return [[1,0],[1,0]]
        self.assertEqual(retrieve_semantic(docs,'query','a',{'analyst'},encode)[0]['source'],'ok')
    def test_no_access_no_encoder(self):
        self.assertEqual(retrieve_semantic([],'q','a',{'analyst'},lambda _: self.fail('encoder called')),[])
    def test_rank(self):
        docs=[Document('a',x,x,frozenset({'analyst'})) for x in ('weak','strong')]
        r=retrieve_semantic(docs,'q','a',{'analyst'},lambda _: [[1,0],[1,1],[1,0]])
        self.assertEqual([x['source'] for x in r],['strong','weak'])
    def test_invalid_vectors(self):
        docs=[Document('a','x','x',frozenset({'analyst'}))]
        for v in ([float('nan'),0],[0,0],[1]):
            with self.assertRaises(ValueError):
                retrieve_semantic(docs,'q','a',{'analyst'},lambda _: [[1,0],v])
