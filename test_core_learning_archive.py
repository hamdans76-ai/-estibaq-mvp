import unittest, tempfile, hashlib, json
from pathlib import Path
from quality_lab.core_learning_archive import archive
from quality_lab.core_model_registry import Registry
class ArchiveTests(unittest.TestCase):
    def result(self):
        return dict(registry=Registry('v1',candidate='v2',status='pending_human_review'),model={'fixture':True},holdout_id='fixture',baseline={'macro_f1':.7},candidate={'macro_f1':.8})
    def test_archive(self):
        with tempfile.TemporaryDirectory() as root:
            m=archive(root,'v2',self.result())
            p=Path(root)/'v2'
            self.assertEqual(m['sha256'],hashlib.sha256((p/'model.joblib').read_bytes()).hexdigest())
            self.assertEqual(json.loads((p/'manifest.json').read_text()),m)
            with self.assertRaises(FileExistsError):
                archive(root,'v2',self.result())
    def test_invalid_version(self):
        with tempfile.TemporaryDirectory() as root:
            for v in ('../outside','v3'):
                with self.assertRaises(ValueError):
                    archive(root,v,self.result())
