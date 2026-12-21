import unittest
from quality_lab.core_intake import deduplicate

class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(tenant='a', is_test=True, source_type='support', source_id='1', text='delay')
    def test_duplicate(self):
        r = deduplicate([self.row]*3, 'a')
        self.assertEqual((len(r['rows']), r['duplicates']), (1,2))
    def test_conflict(self):
        r = deduplicate([self.row, dict(self.row,text='other')], 'a')
        self.assertEqual(r['rows'], [])
        self.assertEqual(r['conflicts'], [('support','1')])
    def test_scope(self):
        r = deduplicate([self.row,dict(self.row,tenant='b'),dict(self.row,is_test=False)], 'a')
        self.assertEqual((len(r['rows']),r['excluded']),(1,2))
    def test_distinct_sources(self):
        self.assertEqual(len(deduplicate([self.row,dict(self.row,source_type='survey')],'a')['rows']),2)
    def test_missing_id(self):
        self.assertEqual(deduplicate([dict(self.row,source_id=None)],'a')['excluded'],1)
    def test_missing_tenant(self):
        with self.assertRaises(ValueError):
            deduplicate([], '')
