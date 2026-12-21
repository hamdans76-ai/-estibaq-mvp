import unittest
from quality_lab.core_learning_cycle import train_candidate
from quality_lab.core_model_registry import Registry
def rows(prefix, texts):
    return [dict(id=prefix+str(i),group_id=prefix+str(i),text=t,sentiment=l,provenance='synthetic test fixture',reviewer_id='fixture',reviewed=True,rights_confirmed=True) for i,(t,l) in enumerate(texts)]
class LearningCycleTests(unittest.TestCase):
    def setUp(self):
        self.train=rows('t',[('خدمة ممتازة','positive'),('خدمة سيئة','negative'),('متى الطلب','neutral')])
        self.holdout=rows('h',[('ممتاز جدا','positive'),('سيئة جدا','negative'),('متى التوصيل','neutral')])
    def test_train(self):
        r=train_candidate(Registry('v1'),'v2',self.train,self.holdout,lambda texts:['neutral']*len(texts))
        self.assertEqual(r['registry'].active,'v1')
        self.assertEqual(len(r['holdout_id']),64)
        self.assertEqual(len(r['model'].predict(['خدمة ممتازة'])),1)
    def test_unreviewed(self):
        self.holdout[0]['reviewed']=False
        with self.assertRaises(ValueError):
            train_candidate(Registry('v1'),'v2',self.train,self.holdout,lambda _:self.fail('called'))
    def test_overlap(self):
        self.holdout[0]['text']=self.train[0]['text']
        with self.assertRaises(ValueError):
            train_candidate(Registry('v1'),'v2',self.train,self.holdout,lambda _:self.fail('called'))
