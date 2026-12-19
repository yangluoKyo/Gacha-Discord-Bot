"""Exercise a copy of the tool and registry in a fresh repository per test."""

import json
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_FIXTURE = _ROOT / "tests" / "fixtures" / "config" / "card_ranges.json"


def entry(start=1, count=1):
    return {"start_id": start, "reserved_count": count}


class CardRangesTest(unittest.TestCase):
    def setUp(self):
        self.repo = Path(self.enterContext(tempfile.TemporaryDirectory()))
        tools = self.repo / "tools"
        tools.mkdir()
        script = shutil.copy(_ROOT / "tools" / "build_cards_json.py", tools)
        self.registry = Path(shutil.copy(_FIXTURE, tools))
        self.cards = self.repo / "staging" / "data" / "cards"
        self.cards.mkdir(parents=True)
        tool = runpy.run_path(str(script))
        self.lookup = tool["get_card_range"]
        self.range_error = tool["CardRangeError"]

    def write_registry(self, data):
        self.registry.write_text(json.dumps(data), encoding="utf-8")

    def test_registry_source(self):
        # A similarly named file next to the series must never supply ranges.
        decoy = self.cards / "card_ranges.json"
        decoy.write_text(json.dumps({"alpha": entry(42)}), encoding="utf-8")
        self.assertEqual(self.lookup(self.cards / "alpha"), (1000, 1099))
        self.registry.unlink()
        with self.assertRaises(FileNotFoundError):
            self.lookup(self.cards / "alpha")

    def test_registered_series(self):
        series = self.cards / "beta"
        series.mkdir()
        self.assertEqual(self.lookup(series), (1100, 1199))

    def test_unregistered_series(self):
        for registry in ({"alpha": entry()}, {}):
            with self.subTest(registry=registry):
                self.write_registry(registry)
                with self.assertRaises(self.range_error) as error:
                    self.lookup(self.cards / "missing")
                self.assertEqual(error.exception.code, "CARD_RANGE_NOT_FOUND")

    def test_valid_series(self):
        for series in ("a", "-", "0", "_", "a0_-" * 8):
            with self.subTest(series=series):
                self.write_registry({series: entry()})
                self.assertEqual(self.lookup(self.cards / series), (1, 1))

    def test_invalid_series(self):
        for series in ("", "a" * 33, "A", "a.b", "a/b", "a ", "a\n", "系列"):
            with self.subTest(series=series):
                self.write_registry({"ok": entry(), series: entry(2)})
                with self.assertRaisesRegex(ValueError, "Invalid series"):
                    self.lookup(self.cards / "ok")

    def test_duplicate_series(self):
        self.registry.write_text(
            '{"a":{"start_id":1,"reserved_count":1},'
            '"a":{"start_id":2,"reserved_count":1}}',
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            self.lookup(self.cards / "a")

    def test_invalid_structure(self):
        for data in ([], None, {"a": []}, {"a": {}}, {"a": {"start_id": 2}}):
            with self.subTest(data=data):
                self.write_registry(data)
                with self.assertRaises(ValueError):
                    self.lookup(self.cards / "a")

    def check_invalid_numbers(self, field):
        for value in (0, -1, True, False, 1.0, 1.5, "1", None):
            with self.subTest(field=field, value=value):
                self.write_registry({"a": {**entry(), field: value}})
                with self.assertRaisesRegex(ValueError, field):
                    self.lookup(self.cards / "a")

    def test_invalid_start_id(self):
        self.check_invalid_numbers("start_id")

    def test_invalid_reserved_count(self):
        self.check_invalid_numbers("reserved_count")

    def test_range_boundaries(self):
        self.write_registry({"a": entry(7), "b": entry(1000, 100)})
        self.assertEqual(self.lookup(self.cards / "a"), (7, 7))
        self.assertEqual(self.lookup(self.cards / "b"), (1000, 1099))

    def test_adjacent_ranges(self):
        self.write_registry({"b": entry(1100, 100), "a": entry(1000, 100)})
        self.assertEqual(self.lookup(self.cards / "b"), (1100, 1199))

    def test_overlapping_ranges(self):
        for start, count in ((1099, 2), (1050, 100), (1001, 3), (1000, 100)):
            with self.subTest(start=start, count=count):
                self.write_registry({"b": entry(start, count), "a": entry(1000, 100)})
                with self.assertRaises(self.range_error) as error:
                    self.lookup(self.cards / "a")
                self.assertEqual(error.exception.code, "CARD_ID_RANGE_OVERLAP")

    def test_unrelated_overlap(self):
        self.write_registry({"a": entry(), "b": entry(4, 2), "c": entry(5)})
        with self.assertRaises(self.range_error) as error:
            self.lookup(self.cards / "a")
        self.assertEqual(error.exception.code, "CARD_ID_RANGE_OVERLAP")

    def test_fixture_isolation(self):
        original = _FIXTURE.read_bytes()
        with tempfile.TemporaryDirectory() as other:
            second = Path(shutil.copy(_FIXTURE, other))
            self.write_registry({"only_here": entry()})
            self.assertNotEqual(self.registry.read_bytes(), original)
            self.assertEqual(second.read_bytes(), original)
            self.assertEqual(_FIXTURE.read_bytes(), original)
