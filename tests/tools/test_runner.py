"""Check the real runner against small suites without running it recursively."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_RUNNER = Path(__file__).resolve().parents[1] / "run_all.py"
_PROJECT = """\
cmake_minimum_required(VERSION 3.16)
project(runner_probe NONE)
enable_testing()
add_test(NAME unit_probe COMMAND "${CMAKE_COMMAND}" -E true)
"""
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
        (self.tests / "engine_integration").mkdir()
        self.integration = self.tests / "engine_integration" / "test_integration.py"
        self.integration.write_text(
            _PROBE.format(success=True).replace("local_probe", "integration_probe"),
            encoding="utf-8",
        )
        (self.repo / "engine").mkdir()
        self.project = self.repo / "engine" / "CMakeLists.txt"
        self.project.write_text(_PROJECT, encoding="utf-8")
        self.runner = shutil.copy(_RUNNER, self.tests)
        (self.repo / "bot").mkdir()
        # Stub npm in the temporary project, including when WSL uses Windows npm.
        if os.name == "nt":
            npm = self.repo / "npm.cmd"
            npm.write_text('@echo off\nif not "%*"=="test" exit /b 1\n'
                           'if not exist fail echo bot_probe\nif exist fail exit /b 1\n')
        else:
            npm = self.repo / "npm"
            npm.write_text('#!/bin/sh\n[ "$*" = test ] && [ ! -e fail ] && echo bot_probe\n')
            npm.chmod(0o755)

    def run_suite(self, success=True):
        probe = self.tests / "tools" / "test_probe.py"
        probe.write_text(_PROBE.format(success=success), encoding="utf-8")
        return self.run_runner()

    def run_runner(self, env=None):
        if env is None:
            env = {**os.environ, "PATH": str(self.repo) + os.pathsep + os.environ["PATH"]}
        return subprocess.run(
            [sys.executable, "-B", self.runner],
            cwd=self.repo,
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )

    def test_default_runner(self):
        result = self.run_suite()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("unit_probe", result.stdout)
        self.assertIn("bot_probe", result.stdout)
        self.assertIn("test_integration_probe", result.stderr)
        self.assertIn("test_local_probe", result.stderr)

    def test_bot_failure(self):
        (self.repo / "bot" / "fail").touch()
        result = self.run_suite()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("test_local_probe", result.stderr)

    def test_missing_cmake(self):
        result = self.run_runner(env={**os.environ, "PATH": str(self.repo)})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cmake", result.stderr)

    def test_build_failure(self):
        self.project.write_text(
            _PROJECT + 'add_custom_target(broken ALL COMMAND "${CMAKE_COMMAND}" -E false)\n',
            encoding="utf-8",
        )
        result = self.run_runner()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--build", result.stderr)

    def test_unit_failure(self):
        self.project.write_text(_PROJECT.replace("-E true", "-E false"), encoding="utf-8")
        result = self.run_suite()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unit_probe", result.stdout)

    def test_no_unit_tests(self):
        self.project.write_text(_PROJECT.split("add_test")[0], encoding="utf-8")
        result = self.run_suite()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No tests were found", result.stderr)

    def test_integration_failure(self):
        self.integration.write_text(_PROBE.format(success=False), encoding="utf-8")
        result = self.run_suite()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("FAILED", result.stderr)

    def test_empty_integration_suite(self):
        self.integration.unlink()
        result = self.run_suite()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No engine integration tests discovered", result.stderr)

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
