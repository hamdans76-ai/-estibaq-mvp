import subprocess
import sys
import unittest

from quality_lab.core_incident_diagnostic import validate_diagnostic


def good():
    return dict(accepted=11, exact_duplicates=1, excluded=2, conflicts=1,
                incident_pair_counts=dict(same_incident_review=4, distinct_incident_reference=32, unresolved=19),
                auto_merge=False)


class IncidentGuardTest(unittest.TestCase):
    def test_valid(self):
        self.assertIsNone(validate_diagnostic(range(11), good()))

    def test_wrong_lookup(self):
        for seen in (range(10), [1]*11):
            with self.assertRaisesRegex(RuntimeError, "lookup"):
                validate_diagnostic(seen, good())

    def test_wrong_admission(self):
        with self.assertRaisesRegex(RuntimeError, "admission"):
            validate_diagnostic(range(11), dict(good(), accepted=12))

    def test_wrong_pairs(self):
        with self.assertRaisesRegex(RuntimeError, "pair"):
            validate_diagnostic(range(11), dict(good(), incident_pair_counts={}))

    def test_automerge(self):
        with self.assertRaisesRegex(RuntimeError, "merge"):
            validate_diagnostic(range(11), dict(good(), auto_merge=True))

    def test_optimized_runtime_retains_guard(self):
        snippet = "from quality_lab.core_incident_diagnostic import validate_diagnostic; validate_diagnostic([], {})"
        result = subprocess.run([sys.executable, "-O", "-c", snippet], capture_output=True, text=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unexpected scoped lookup count", result.stderr)


if __name__ == "__main__":
    unittest.main()
