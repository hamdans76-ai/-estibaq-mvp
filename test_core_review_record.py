import unittest
from datetime import datetime,timezone
from quality_lab.core_review_record import record
class ReviewRecordTests(unittest.TestCase):
    def invoke(self, **overrides):
        case=dict(id='1',text='ماني راضي',group_id='g',provenance='synthetic fixture',tenant='a',is_test=True)
        args=dict(tenant='a',reviewer='r',roles={'model_reviewer'},now=datetime.now(timezone.utc),rights_confirmed=True)
        args.update(overrides)
        return record(case,'negative',**args)
    def test_training_only(self):
        self.assertEqual(self.invoke()['split'],'training_only')
    def test_denied(self):
        with self.assertRaises(PermissionError): self.invoke(roles={'analyst'})
    def test_tenant(self):
        with self.assertRaises(PermissionError): self.invoke(tenant='b')
    def test_rights(self):
        with self.assertRaises(ValueError): self.invoke(rights_confirmed=False)
