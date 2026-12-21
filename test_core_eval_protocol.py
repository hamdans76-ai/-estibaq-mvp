import unittest
from quality_lab.core_eval_protocol import validate_holdout

class HoldoutTests(unittest.TestCase):
    def setUp(self):
        self.rows=[dict(id=str(i),text=t,group_id=str(i),provenance='synthetic fixture',
                        reviewer_id='fixture',reviewed=True,rights_confirmed=True,sentiment=s)
                   for i,(t,s) in enumerate([('زين','positive'),('سيئ','negative'),('اليوم','neutral')])]
    def test_valid(self):
        self.assertEqual(validate_holdout([],self.rows),dict(positive=1,negative=1,neutral=1))
    def test_overlap(self):
        with self.assertRaises(ValueError):
            validate_holdout([{'text':'زَين'}],self.rows)
    def test_group(self):
        with self.assertRaises(ValueError):
            validate_holdout([{'text':'other','group_id':'0'}],self.rows)
    def test_unreviewed(self):
        self.rows[0]['reviewed']=False
        with self.assertRaises(ValueError):
            validate_holdout([],self.rows)
    def test_missing_class(self):
        with self.assertRaises(ValueError):
            validate_holdout([],self.rows[:2])
