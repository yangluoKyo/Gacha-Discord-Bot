"""Check the real runner against small suites without running it recursively."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_RUNNER = Path(__file__).resolve().parents[1] / "run_all.py"
_PROBE = """\
import unittest


class Probe(unittest.TestCase):
    def test_local_probe(self):
        self.assertTrue({success})
"""


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.repo = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.tests = self.repo / "tests"
        (self.tests / "tools").mkdir(parents=True)
        self.runner = shutil.copy(_RUNNER, self.tests)

    def run_suite(self, success=True):
        probe = self.tests / "tools" / "test_probe.py"
        probe.write_text(_PROBE.format(success=success), encoding="utf-8")
        return self.run_runner()

    def run_runner(self):
        return subprocess.run(
            [sys.executable, "-B", self.runner],
            cwd=self.repo,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )

    def test_default_runner(self):
        result = self.run_suite()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("test_local_probe", result.stderr)

    def test_excludes_deployment(self):
        # Only a synthetic sentinel exists in this temporary repository.
        deploy = self.tests / "deploy"
        deploy.mkdir()
        (deploy / "__init__.py").touch()
        (deploy / "test_sentinel.py").write_text(
            'raise AssertionError("deployment suite imported")\n', encoding="utf-8"
        )
        result = self.run_suite()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("test_local_probe", result.stderr)

    def test_failure_propagation(self):
        result = self.run_suite(success=False)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("FAIL: test_local_probe", result.stderr)

    def test_empty_suite_is_not_success(self):
        result = self.run_runner()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No content tool tests discovered", result.stderr)
