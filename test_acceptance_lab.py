import ast
import hmac
import unittest
import json
from pathlib import Path
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock
from qeu_monitoring import historical_alerts

class Stop(Exception): pass
class Rerun(Exception): pass
class State(dict):
    __setattr__ = dict.__setitem__
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc
class Acceptance(unittest.TestCase):
    def test_login(self):
        tree = ast.parse(Path("app.py").read_text())
        node = next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="require_admin_login")
        st = Mock()
        st.session_state = State()
        from contextlib import nullcontext
        st.form.return_value = nullcontext()
        st.stop.side_effect = Stop
        st.rerun.side_effect = Rerun
        st.form_submit_button.return_value = True
        st.text_input.return_value = "خطأ"
        clock = Mock()
        clock.monotonic.return_value = 100
        env = dict(st=st,hmac=hmac,time=clock,ADMIN_PASSWORD="اختبار")
        exec(compile(ast.Module(body=[node],type_ignores=[]),"app.py","exec"),env)
        for _ in range(5):
            with self.assertRaises(Stop): env["require_admin_login"]()
        self.assertEqual(st.session_state["admin_locked_until"],160)
        st.text_input.return_value = "اختبار"
        with self.assertRaises(Stop): env["require_admin_login"]()
        self.assertFalse(st.session_state.get("admin_authenticated",False))
        clock.monotonic.return_value = 161
        with self.assertRaises(Rerun): env["require_admin_login"]()
        self.assertTrue(st.session_state["admin_authenticated"])
    def test_coverage(self):
        now = datetime(2026,12,12,12,tzinfo=timezone.utc)
        days = [(now.date()-timedelta(days=i)).isoformat() for i in range(30)]
        rows = [dict(category="delivery",sentiment="negative",author_token=str(i),published_at=(now-timedelta(hours=1 if i<5 else 25)).isoformat(),urgency_score=9,evidence_status="verified") for i in range(8)]
        self.assertEqual(historical_alerts(rows,days,now)[0][3],"red")
        for i in (0,1,29):
            self.assertEqual(historical_alerts(rows,days[:i]+days[i+1:],now),[])
    def test_dataset(self):
        rows = [json.loads(s) for s in Path("audit/saudi_eval_100.jsonl").read_text().splitlines()]
        self.assertEqual(len(rows),100)
        self.assertEqual(len({r["text"] for r in rows}),100)
        self.assertTrue(all(r["synthetic"] for r in rows))
