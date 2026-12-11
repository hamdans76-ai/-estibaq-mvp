import ast
import unittest
from pathlib import Path
from unittest.mock import Mock
import re

class Security(unittest.TestCase):
    def setUp(self):
        tree = ast.parse(Path("app.py").read_text())
        names = {"analyze_with_ai", "send_whatsapp_alert", "redact_basic_pii"}
        self.env = dict(ENABLE_EXTERNAL_CALLS=False, OpenAI=Mock(), TwilioClient=Mock(), re=re)
        exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names], type_ignores=[]), "app.py", "exec"), self.env)
    def test_external_disabled(self):
        with self.assertRaises(ValueError):
            self.env["analyze_with_ai"]("تأخر الطلب", "QR", "عرعر")
        self.assertFalse(self.env["send_whatsapp_alert"]({}, "عرعر")[0])
        self.env["OpenAI"].assert_not_called()
        self.env["TwilioClient"].assert_not_called()
    def test_length(self):
        self.env["ENABLE_EXTERNAL_CALLS"] = True
        with self.assertRaises(ValueError):
            self.env["analyze_with_ai"]("س"*2001, "QR", "عرعر")
        self.env["OpenAI"].assert_not_called()
    def test_redaction(self):
        text = self.env["redact_basic_pii"]("٠٥٠١٢٣٤٥٦٧ test@example.invalid")
        self.assertNotIn("0501234567", text)
        self.assertNotIn("test@example.invalid", text)
