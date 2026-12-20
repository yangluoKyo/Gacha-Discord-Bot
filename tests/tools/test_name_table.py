"""D8 plan B: the engine's NFD table is committed and the build never runs Python."""

import importlib.util
import re
import unicodedata
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_TABLE = _ROOT / "engine" / "src" / "name_table.inc"
_spec = importlib.util.spec_from_file_location(
    "generate_name_table", _ROOT / "tools" / "generate_name_table.py"
)
generate_name_table = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(generate_name_table)


class NameTableTest(unittest.TestCase):
    def test_build_has_no_python_step(self):
        cmake = (_ROOT / "engine" / "CMakeLists.txt").read_text(encoding="utf-8")
        self.assertNotIn("Python3", cmake)
        self.assertNotIn("generate_name_table", cmake)
        self.assertFalse((_ROOT / "engine" / "generate_name_table.py").exists())

    def test_committed_table_names_its_unicode_version(self):
        header = _TABLE.read_bytes().split(b"\n", 2)[1].decode("ascii")
        self.assertRegex(header, r"^// Unicode \d+\.\d+\.\d+: ")
        self.assertNotIn(b"\r", _TABLE.read_bytes())

    def test_committed_table_matches_generator(self):
        recorded = re.search(r"Unicode (\S+):", _TABLE.read_text(encoding="ascii")).group(1)
        if recorded != unicodedata.unidata_version:
            self.skipTest(f"table is Unicode {recorded}, "
                          f"this Python has {unicodedata.unidata_version}")
        self.assertEqual(_TABLE.read_text(encoding="ascii"), generate_name_table.render())


if __name__ == "__main__":
    unittest.main()
