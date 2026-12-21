import unittest
from datetime import datetime, timezone
from quality_lab.core_pipeline import run
from quality_lab.core_knowledge import Document
from quality_lab.core_semantic import retrieve_semantic

class SecurityBoundaryTests(unittest.TestCase):
    def test_denied_pipeline_never_consumes_inputs(self):
        def forbidden():
            raise AssertionError('unauthorized input access')
            yield
        for roles in (None, 'analyst', ['analyst'], {'viewer'}, set()):
            with self.subTest(roles=roles):
                with self.assertRaises(PermissionError):
                    run(forbidden(),forbidden(),'demo',roles,datetime.now(timezone.utc))
    def test_encoder_not_called_for_denied_documents(self):
        docs=[Document('other','private','secret',frozenset({'analyst'})),
              Document('demo','restricted','secret',frozenset({'admin'})),
              Document('demo','live','secret',frozenset({'analyst'}),False)]
        def forbidden(texts):
            self.fail('encoder called with no authorized synthetic documents')
        self.assertEqual(retrieve_semantic(docs,'query','demo',{'analyst'},forbidden),[])
    def test_invalid_limits_fail_closed(self):
        docs=[Document('demo','allowed','text',frozenset({'analyst'}))]
        def forbidden(texts):
            self.fail('invalid request reached encoder')
        for limit in (0,21,True,-1,None):
            self.assertEqual(retrieve_semantic(docs,'query','demo',{'analyst'},forbidden,limit),[])
