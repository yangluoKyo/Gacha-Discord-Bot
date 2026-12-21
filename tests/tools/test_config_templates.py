"""Check isolated copies of the first-install templates against S§5.3–5.4."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_CONFIG = _ROOT / "config"
_FIXTURES = _ROOT / "tests" / "fixtures" / "config"


class ConfigTemplatesTest(unittest.TestCase):
    def load_copy(self, source):
        repo = Path(self.enterContext(tempfile.TemporaryDirectory()))
        config = repo / "config"
        config.mkdir()
        path = shutil.copyfile(source, config / source.name)
        with path.open(encoding="utf-8") as stream:
            return json.load(stream)

    def test_pool_structure(self):
        # Keep both states in the fixture, whatever the approved D5 values are.
        sources = [_FIXTURES / "pool.json"]
        if (_CONFIG / "pool.json").exists():
            sources.append(_CONFIG / "pool.json")

        for source in sources:
            with self.subTest(source=source):
                pool = self.load_copy(source)
                self.assertIsInstance(pool, dict)
                self.assertEqual(pool.keys(), {"series"})
                series = pool["series"]
                self.assertIsInstance(series, dict)
                for name, entry in series.items():
                    self.assertRegex(name, r"^[a-z0-9_-]{1,32}\Z")
                    self.assertIsInstance(entry, dict)
                    self.assertIs(type(entry["active"]), bool, name)
                if source.parent == _FIXTURES:
                    self.assertIs(series["alpha"]["active"], True)
                    self.assertIs(series["beta"]["active"], False)

    def test_settings_structure_and_integer_types(self):
        settings = self.load_copy(_CONFIG / "settings.json")
        self.assertIsInstance(settings, dict)
        self.assertEqual(
            settings.keys(), {"daily_reset_utc_hour", "rarity_rates_bp", "ur_pity"}
        )
        self.assertIs(type(settings["daily_reset_utc_hour"]), int)
        fields = {
            "rarity_rates_bp": {"N", "R", "SR", "SSR", "UR"},
            "ur_pity": {"start_after_misses", "increase_per_miss_bp", "max_rate_bp"},
        }
        for group, keys in fields.items():
            values = settings[group]
            self.assertIsInstance(values, dict)
            self.assertEqual(values.keys(), keys)
            for key, value in values.items():
                # bool is an int subclass and 200.0 compares equal to 200.
                self.assertIs(type(value), int, f"{group}.{key}")

    def test_reset_and_rarity_defaults(self):
        settings = self.load_copy(_CONFIG / "settings.json")
        self.assertEqual(settings["daily_reset_utc_hour"], 9)
        self.assertEqual(
            settings["rarity_rates_bp"],
            {"N": 4000, "R": 3600, "SR": 1800, "SSR": 400, "UR": 200},
        )

    def test_ur_pity_defaults(self):
        settings = self.load_copy(_CONFIG / "settings.json")
        self.assertEqual(
            settings["ur_pity"],
            {
                "start_after_misses": 50,
                "increase_per_miss_bp": 200,
                "max_rate_bp": 10000,
            },
        )
