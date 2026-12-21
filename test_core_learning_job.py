import unittest, tempfile
from pathlib import Path
from quality_lab.core_learning_job import run_job
from quality_lab.core_model_registry import Registry

def rows(prefix, pairs):
    return [dict(id=prefix+str(i),group_id=prefix+str(i),text=t,sentiment=l,provenance='synthetic fixture',reviewer_id='fixture',reviewed=True,rights_confirmed=True) for i,(t,l) in enumerate(pairs)]

class LearningJobTests(unittest.TestCase):
    def test_end_to_end(self):
        train=rows('t',[('خدمة ممتازة','positive'),('خدمة سيئة','negative'),('متى الطلب','neutral')])
        holdout=rows('h',[('ممتاز جدا','positive'),('سيئة جدا','negative'),('متى التوصيل','neutral')])
        with tempfile.TemporaryDirectory() as root:
            r=run_job(root,Registry('v1'),'v2',train,holdout,lambda texts:['neutral']*len(texts))
            self.assertEqual(r['registry'].active,'v1')
            self.assertTrue((Path(root)/'v2'/'manifest.json').is_file())
            self.assertEqual(r['manifest']['status'],r['registry'].status)
