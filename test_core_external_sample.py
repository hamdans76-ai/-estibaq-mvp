import unittest
from quality_lab.core_external_sample import clean, prepare

def row(ident, label, text):
    return {"id": ident, "metadata": {"sentiment": label},
            "conversation": [{"role": "agent", "content": "كلام الوكيل"},
                             {"role": "user", "content": text}]}

class ExternalSampleTests(unittest.TestCase):
    def test_only_first_customer_turn(self):
        rows, counts = prepare([row("1", "synthetic-label", "وين طلبي من امس")])
        self.assertEqual(rows, [("وين طلبي من امس", "synthetic-label")])
        self.assertEqual(counts["invalid"], 0)
    def test_remove_numeric_and_contact_tokens(self):
        self.assertEqual(clean("وين طلبي ١٢٣؟ @account user@example.com"), "وين طلبي")
    def test_duplicate_normalized_text_and_label(self):
        rows, counts = prepare([row("1", "a", "وين طلبي 123"), row("2", "a", "وين طلبي 456")])
        self.assertEqual(len(rows), 1)
        self.assertEqual(counts["duplicates"], 1)
    def test_conflicting_duplicate_not_admitted(self):
        rows, counts = prepare([row("1", "a", "وين طلبي"), row("2", "b", "وين طلبي")])
        self.assertEqual(rows, [])
        self.assertEqual(counts["conflicts"], 2)
    def test_duplicate_id_fails(self):
        with self.assertRaises(ValueError):
            prepare([row("1", "a", "وين طلبي"), row("1", "a", "وين شحنتي")])
    def test_no_label_invalid(self):
        rows, counts = prepare([row("1", None, "وين طلبي")])
        self.assertEqual(rows, [])
        self.assertEqual(counts["invalid"], 1)
