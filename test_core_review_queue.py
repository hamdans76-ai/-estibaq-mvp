import unittest
from quality_lab.core_review_queue import queue
class ReviewQueueTests(unittest.TestCase):
    def test_order(self):
        rows=[dict(id='a',text='الطلب اليوم',local_label='neutral',camel_label='positive'),dict(id='b',text='صار حريق',local_label='neutral',camel_label='neutral'),dict(id='c',text='ماني راضي',local_label='negative',camel_label='positive')]
        self.assertEqual([r['id'] for r in queue(rows)],['b','c','a'])
    def test_consensus(self):
        self.assertEqual(queue([dict(id='a',text='الطلب اليوم',local_label='neutral',camel_label='neutral')]),[])
    def test_no_labels(self):
        result=queue([dict(id='a',text='لين متى',local_label='negative',camel_label='negative')])
        self.assertNotIn('sentiment',result[0])
        self.assertEqual(result[0]['reason'],'review_implicit')
