import unittest
from unittest.mock import patch
from quality_lab.core_review_training import train_reviewed
class ReviewTrainingTests(unittest.TestCase):
    def setUp(self):
        self.r=dict(id='1',text='ماني راضي',group_id='g',provenance='fixture',reviewer_id='r',tenant='a',is_test=True,reviewed=True,rights_confirmed=True,split='training_only',sentiment='negative')
        self.h=dict(self.r,id='2',text='زين',group_id='h',split='independent_holdout',sentiment='positive')
    def invoke(self,records,holdout):
        return train_reviewed(None,None,'v2',records,holdout,None,tenant='a')
    @patch('quality_lab.core_review_training.run_job',return_value={'registry':'fixture'})
    def test_prepared(self,job):
        result=self.invoke([self.r,self.r],[self.h])
        self.assertEqual(result['preparation']['duplicates'],1)
        self.assertEqual(len(job.call_args.args[3]),1)
    def test_foreign_holdout(self):
        with self.assertRaises(ValueError): self.invoke([self.r],[dict(self.h,tenant='b')])
    def test_conflicts(self):
        with self.assertRaises(ValueError): self.invoke([self.r,dict(self.r,sentiment='positive')],[self.h])
    def test_training_not_holdout(self):
        with self.assertRaises(ValueError): self.invoke([self.r],[self.r])
