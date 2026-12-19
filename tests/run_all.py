"""Run registered local suites only. Deployment rehearsals run separately."""

import unittest
from pathlib import Path


def main() -> int:
    # Only content tools are implemented so far. Never discover from tests/ itself.
    tools = Path(__file__).resolve().parent / "tools"
    suite = unittest.defaultTestLoader.discover(str(tools))
    if not suite.countTestCases():
        raise SystemExit("No content tool tests discovered")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
