import unittest,tempfile
from pathlib import Path
from quality_lab.connect_profile_store import ProfileStore
from quality_lab.connect_org_profile import profile

class ProfileStoreTests(unittest.TestCase):
    def test_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            path=str(Path(d)/"profiles.sqlite")
            p=profile("منشأة","SA","food",1,tenant="a",roles={"owner"})
            ProfileStore(path).save(p,tenant="a",roles={"owner"})
            s=ProfileStore(path)
            self.assertEqual(s.load(tenant="a",roles={"owner"}),p)
            self.assertIsNone(s.load(tenant="b",roles={"owner"}))
            with self.assertRaises(PermissionError):
                s.save(p,tenant="b",roles={"owner"})
            with self.assertRaises(PermissionError):
                s.load(tenant="a",roles={"analyst"})
