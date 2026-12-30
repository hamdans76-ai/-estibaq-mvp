import unittest
from unittest.mock import patch
from quality_lab.core_nlp import analyze
from quality_lab.core_minimax_shadow import compare, ReplayProvider, FIXTURES

class ShadowTests(unittest.TestCase):
    def setUp(self):
        self.text=FIXTURES["delay"]
        self.replay=ReplayProvider({"delay":'{"sentiment":"positive"}'})
    def run_candidate(self, raw):
        return compare(self.text, fixture_id="delay", enabled=True,
                       replay=ReplayProvider({"delay":raw}))
    def unchanged(self, c, text=None):
        self.assertEqual(c.baseline, analyze(self.text if text is None else text))
        self.assertEqual(c.selected,"existing_nlp")
        self.assertFalse(c.release_authorized)
    def test_default_no_provider_call(self):
        with patch.object(ReplayProvider,"run",side_effect=AssertionError) as call:
            c=compare(self.text, fixture_id="delay", replay=self.replay)
            self.assertEqual(c.candidate.status,"disabled"); call.assert_not_called()
            self.unchanged(c)
    def test_missing_replay(self):
        c=compare(self.text,fixture_id="delay",enabled=True)
        self.assertEqual(c.candidate.status,"unavailable"); self.unchanged(c)
    def test_disagreement_never_replaces_baseline(self):
        c=self.run_candidate('{"sentiment":"positive"}')
        self.assertEqual(c.candidate.status,"review_only")
        self.assertEqual(c.candidate.sentiment,"positive")
        self.unchanged(c)
        self.assertEqual(c.baseline["sentiment"],"negative")
    def test_nonfixture_denied(self):
        text="نص مختلف من منشأة"
        with patch.object(ReplayProvider,"run") as call:
            c=compare(text,fixture_id="delay",enabled=True,replay=self.replay)
            call.assert_not_called()
        self.assertEqual(c.candidate.status,"denied_nonfixture"); self.unchanged(c,text)
    def test_unknown_provider(self):
        c=compare(self.text,provider="unknown",enabled=True,replay=self.replay)
        self.assertEqual(c.candidate.status,"unavailable"); self.unchanged(c)
    def test_failures_are_nonblocking(self):
        with patch.object(ReplayProvider,"run",side_effect=TimeoutError("private")):
            c=compare(self.text,fixture_id="delay",enabled=True,replay=self.replay)
        self.assertEqual(c.candidate.status,"provider_error"); self.unchanged(c)
        self.assertNotIn("private",repr(c))
    def test_invalid_outputs(self):
        for raw in ('{}','not json','{"sentiment":"negative","action":"send"}',
                    '{"sentiment":"negative","sentiment":"positive"}',
                    '{"sentiment":NaN}','{"sentiment":[]}', 'x'*1025):
            with self.subTest(raw=raw[:80]):
                c=self.run_candidate(raw)
                self.assertEqual(c.candidate.status,"invalid_response"); self.unchanged(c)
    def test_other_provider_slots(self):
        for name in ("openai","anthropic","minimax"):
            c=compare(self.text,fixture_id="delay",provider=name,enabled=True,replay=self.replay)
            self.assertEqual(c.candidate.provider,name); self.unchanged(c)
    def test_explicit_enable_only(self):
        c=compare(self.text,fixture_id="delay",enabled=1,replay=self.replay)
        self.assertEqual(c.candidate.status,"disabled")
    def test_missing_result(self):
        c=self.run_candidate(None); self.assertEqual(c.candidate.status,"unavailable"); self.unchanged(c)
    def test_no_network_attempt(self):
        with patch("socket.socket",side_effect=AssertionError("network forbidden")):
            c=self.run_candidate('{"sentiment":"neutral"}')
        self.assertEqual(c.candidate.status,"review_only"); self.unchanged(c)

if __name__ == "__main__":
    unittest.main()
