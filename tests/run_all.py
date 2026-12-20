"""Run registered local suites only. Deployment rehearsals run separately."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent


def run_suite(directory: str, label: str) -> bool:
    suite = unittest.TestLoader().discover(str(TESTS / directory))
    if not suite.countTestCases():
        raise SystemExit(f"No {label} tests discovered")
    return unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful()


def run_bot_tests() -> bool:
    npm = "npm.cmd" if os.name == "nt" else "npm"
    try:
        return subprocess.run([npm, "test"], cwd=TESTS.parent / "bot").returncode == 0
    except OSError as exc:
        print(f"Bot test command failed: {exc}", file=sys.stderr)
        return False


def main() -> int:
    # Register suites explicitly. Never discover from tests/ (includes deployment).
    with tempfile.TemporaryDirectory(prefix="inudoge-build-") as build:
        try:
            subprocess.run(
                ["cmake", "-S", TESTS.parent / "engine", "-B", build,
                 "-DCMAKE_BUILD_TYPE=Release", "-DINUDOGE_TEST_HELPER=ON"],
                check=True,
            )
            subprocess.run(
                ["cmake", "--build", build, "--config", "Release", "-j4"], check=True
            )
            unit = subprocess.run(
                ["ctest", "-C", "Release", "-V", "--no-tests=error"], cwd=build
            )
        except (OSError, subprocess.CalledProcessError) as exc:
            print(f"Engine build or test command failed: {exc}", file=sys.stderr)
            return 1

        os.environ["INUDOGE_TEST_BUILD"] = build
        integration = run_suite("engine_integration", "engine integration")
        bot = run_bot_tests()
        tools = run_suite("tools", "content tool")
        return 0 if unit.returncode == 0 and integration and bot and tools else 1


if __name__ == "__main__":
    raise SystemExit(main())
