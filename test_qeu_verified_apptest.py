"""Real Streamlit widget smoke test, with a fake read-only database."""
import importlib.util
import unittest

@unittest.skipUnless(importlib.util.find_spec("streamlit"), "Streamlit not installed")
class QeuAppTest(unittest.TestCase):
    def test_real_and_test_views_are_isolated(self):
        from streamlit.testing.v1 import AppTest
        at=AppTest.from_string("""
import streamlit as st
from unittest.mock import Mock
from datetime import datetime, timezone
from qeu_monitoring import render
from test_qeu_verified_alerts import complaint
client=Mock()
q=client.table.return_value.select.return_value
q.eq.return_value=q
q.order.return_value=q
q.range.return_value=q
def select_flag(key,value):
    if key=="is_test":
        now=datetime.now(timezone.utc).isoformat()
        q.execute.return_value.data=[complaint(i,is_test=value,published_at=now)
                                     for i in range(5 if value else 3)]
    return q
q.eq.side_effect=select_flag
render(client,st)
""").run()
        self.assertFalse(at.exception)
        metrics={m.label:m.value for m in at.metric}
        self.assertEqual(metrics["السجلات المتاحة"],"3")
        self.assertEqual(metrics["أنماط الإنذار خلال 24 ساعة"],"1")
        at.checkbox[0].set_value(True).run()
        self.assertFalse(at.exception)
        metrics={m.label:m.value for m in at.metric}
        self.assertEqual(metrics["السجلات المتاحة"],"5")
        self.assertEqual(metrics["أنماط الإنذار خلال 24 ساعة"],"0")
        self.assertEqual(metrics["الإنذارات التاريخية"],"0")
        self.assertTrue(any("اصطناعية" in w.value for w in at.warning))

if __name__=="__main__":
    unittest.main()
