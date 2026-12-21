import unittest
from quality_lab.core_knowledge import Document, retrieve

class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.docs = [
            Document("a", "policy-a", "تأخير الطلب", frozenset({"support"})),
            Document("b", "policy-b", "تأخير الطلب", frozenset({"support"})),
            Document("a", "private", "تأخير الطلب", frozenset({"admin"})),
            Document("a", "live", "تأخير الطلب", frozenset({"support"}), False),
        ]
    def test_scope(self):
        self.assertEqual([x["source"] for x in retrieve(self.docs, "تاخير", "a", {"support"})], ["policy-a"])
    def test_no_role(self):
        self.assertEqual(retrieve(self.docs, "الطلب", "a", set()), [])
    def test_no_match(self):
        self.assertEqual(retrieve(self.docs, "المخزون", "a", {"support"}), [])
    def test_unknown_tenant(self):
        self.assertEqual(retrieve(self.docs, "الطلب", "c", {"support"}), [])
    def test_invalid_limit(self):
        self.assertEqual(retrieve(self.docs, "الطلب", "a", {"support"}, 0), [])
