import unittest
from datetime import datetime, timezone
from quality_lab.core_pipeline import run

class PipelineReviewTests(unittest.TestCase):
    def test_review_and_isolation(self):
        row=dict(tenant='a',is_test=True,source_type='support',source_id='1',text='التوصيل صار حريق')
        result=run([row,row,dict(row,tenant='b')],[],'a',{'analyst'},datetime.now(timezone.utc))
        self.assertEqual(len(result['complaint_review']),1)
        review=result['complaint_review'][0]
        self.assertEqual(review['cause']['categories'][0]['category'],'delivery')
        self.assertEqual(review['severity']['priority'],'urgent_review')
        self.assertIsNone(review['severity']['verified_severity'])
        self.assertFalse(result['risk']['patterns'])
        self.assertFalse(result['risk']['historical'])
