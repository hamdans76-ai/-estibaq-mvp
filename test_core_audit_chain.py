import unittest
from quality_lab.core_audit_chain import AuditChain

class AuditChainTests(unittest.TestCase):
    def setUp(self):
        self.chain=AuditChain(b'k'*32)
        self.chain.append({'outcome':'denied'})
        self.chain.append({'outcome':'completed'})
        self.checkpoint=self.chain.checkpoint()
    def test_valid(self):
        self.assertTrue(self.chain.verify(self.checkpoint))
    def test_edit(self):
        self.chain.entries[0]['event']['outcome']='completed'
        self.assertFalse(self.chain.verify(self.checkpoint))
    def test_reorder(self):
        self.chain.entries.reverse()
        self.assertFalse(self.chain.verify(self.checkpoint))
    def test_truncation(self):
        self.chain.entries.pop()
        self.assertFalse(self.chain.verify(self.checkpoint))
    def test_wrong_key(self):
        other=AuditChain(b'z'*32)
        other.entries=self.chain.entries
        self.assertFalse(other.verify(self.checkpoint))
