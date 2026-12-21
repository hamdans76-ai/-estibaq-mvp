import unittest
from quality_lab.core_review_dataset import prepare
class ReviewDatasetTests(unittest.TestCase):
    def setUp(self):
        self.r=dict(id='1',text='ماني راضي',group_id='g',provenance='fixture',reviewer_id='r',tenant='a',is_test=True,reviewed=True,rights_confirmed=True,split='training_only',sentiment='negative')
    def test_duplicate(self):
        self.assertEqual(prepare([self.r,self.r],'a')['duplicates'],1)
    def test_conflict(self):
        self.assertEqual(prepare([self.r,dict(self.r,sentiment='positive')],'a')['conflicts'],2)
    def test_scope(self):
        self.assertEqual(prepare([self.r],'b')['excluded'],1)
    def test_holdout(self):
        self.assertEqual(prepare([self.r],'a',[dict(self.r,id='2',text='غير النص')])['excluded'],1)
    def test_id_conflict(self):
        self.assertEqual(prepare([self.r,dict(self.r,text='نص آخر')],'a')['conflicts'],2)
