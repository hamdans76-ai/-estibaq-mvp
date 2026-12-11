import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace
from streamlit.testing.v1 import AppTest

class AppUI(unittest.TestCase):
    def test_feedback_and_admin(self):
        db = Mock()
        db.table.return_value.insert.return_value.execute.return_value = SimpleNamespace(data=[])
        response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"sentiment":"سلبي","urgency_score":9,"root_cause":"تأخر التوصيل"}'))])
        ai = Mock()
        ai.chat.completions.create.return_value = response
        with patch("supabase.create_client",return_value=db), patch("openai.OpenAI",return_value=ai), patch("twilio.rest.Client") as twilio:
            at = AppTest.from_file("app.py")
            at.secrets.update({"ADMIN_PASSWORD":"اختبار","ENABLE_EXTERNAL_CALLS":"true","OPENAI_API_KEY":"fake","SUPABASE_URL":"https://example.invalid","SUPABASE_SERVICE_ROLE_KEY":"fake"})
            at.run()
            self.assertFalse(at.exception)
            at.text_area[0].set_value("طلبي للحين ما وصل")
            at.button[0].click().run()
            self.assertFalse(at.exception)
            self.assertTrue(at.success)
            db.table.return_value.insert.assert_called_once()
            record = db.table.return_value.insert.call_args.args[0]
            self.assertTrue(record["early_warning"])
            self.assertEqual(record["sentiment"],"سلبي")
            twilio.assert_not_called()
            db.table.return_value.select.return_value.order.return_value.execute.return_value = SimpleNamespace(data=[dict(record,created_at="2026-12-12T00:00:00Z")])
            at.sidebar.radio[0].set_value("لوحة الإدارة").run()
            self.assertFalse(at.exception)
            at.text_input[0].set_value("اختبار")
            at.button[0].click().run()
            self.assertFalse(at.exception)
            self.assertTrue(any(m.label=="الإنذارات المبكرة" and m.value=="1" for m in at.metric))
