import unittest
from time import perf_counter
from quality_lab.core_intake import deduplicate

class IntakeLoadTests(unittest.TestCase):
    def test_large_mixed_batch(self):
        rows=[dict(tenant='demo',is_test=True,source_type='support',source_id=str(i),text='تأخر الطلب') for i in range(10000)]
        batch=rows+rows[:2000]+[dict(r,tenant='foreign') for r in rows[:1000]]+[dict(rows[0],text='conflict')]+[dict(rows[1],is_test=False)]
        start=perf_counter()
        result=deduplicate(batch,'demo')
        elapsed=perf_counter()-start
        self.assertEqual(len(result['rows']),9999)
        self.assertEqual(result['duplicates'],1999)
        self.assertEqual(result['excluded'],1001)
        self.assertEqual(result['conflicts'],[('support','0')])
        self.assertTrue(all(r['tenant']=='demo' and r['is_test'] is True for r in result['rows']))
        print(f'ESTIBAQ_INTAKE_LOAD rows={len(batch)} elapsed_seconds={elapsed:.6f}')
