"""Run the real generator against complete, isolated staging copies."""

import base64
import io
import json
import os
import shutil
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from test_card_generation import StagedSeriesCase

_ROOT = Path(__file__).resolve().parents[2]
_FIXTURES = _ROOT / "tests" / "fixtures" / "config"
# One opaque pixel. Use real image bytes without a third-party dependency.
_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8A"
    "AQUBAScY42YAAAAASUVORK5CYII="
)
_IMAGES = {
    "beta": ("[N]café.png",),
    "alpha": ("[N]café.png", "[R]b.png", "[SR]c.png", "[SSR]d.png", "[UR]e.png"),
    "gamma": ("[SR]old.png",),
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class StagingValidationTest(StagedSeriesCase):
    def setUp(self):
        sources = (
            _FIXTURES / "card_ranges.json",
            _FIXTURES / "pool.json",
            _ROOT / "config" / "settings.json",
        )
        originals = {path: path.read_bytes() for path in sources}
        super().setUp()
        self.addCleanup(self.check_sources, originals)
        self.data = self.cards.parent
        self.config = self.data / "config"
        self.config.mkdir()
        shutil.copy(_FIXTURES / "pool.json", self.config)
        shutil.copy(_ROOT / "config" / "settings.json", self.config)

        # Register gamma only in this copy. It is absent from the pool.
        ranges = read_json(self.registry)
        ranges["gamma"] = {"start_id": 1200, "reserved_count": 100}
        self.registry.write_text(json.dumps(ranges), encoding="utf-8")
        for series, images in _IMAGES.items():
            directory = self.cards / series
            directory.mkdir(exist_ok=True)
            for filename in images:
                (directory / filename).write_bytes(_PNG)

    def check_sources(self, originals):
        for path, content in originals.items():
            self.assertEqual(path.read_bytes(), content, str(path))

    def generate(self, *series):
        for name in series:
            result = self.invoke(self.cards / name)
            self.assertEqual(result.returncode, 0, result.stderr)

    def reject(self, code, series="alpha"):
        before = self.snapshot(self.repo)
        # Capture Unicode filenames without depending on the console code page.
        with redirect_stderr(io.StringIO()) as err:
            status = self.tool["_main"]([str(self.cards / series)])
        self.assertNotEqual(status, 0)
        self.assertIn(code, err.getvalue())
        self.assertEqual(self.snapshot(self.repo), before)
        return err.getvalue()

    def all_cards(self):
        result = {}
        ids = set()
        for series in _IMAGES:
            manifest = read_json(self.cards / series / "cards.json")
            self.assertEqual(manifest["series"], series)
            self.assertIsInstance(manifest["cards"], list)
            for card in manifest["cards"]:
                self.assertRegex(card["id"], r"^[1-9][0-9]*\Z")
                self.assertNotIn(card["id"], ids)
                ids.add(card["id"])
                self.assertIs(type(card["weight"]), int)
                self.assertIsInstance(card["name"], str)
                self.assertIn(card["rarity"], ("N", "R", "SR", "SSR", "UR"))
                filename = card["image_path"]
                self.assertEqual(Path(filename).name, filename)
                stem = f"[{card['rarity']}]{card['name']}"
                self.assertEqual(Path(filename).stem, stem)
                self.assertEqual((self.cards / series / filename).read_bytes(), _PNG)
                self.assertNotIn((series, filename), result)
                result[series, filename] = card
        return result

    def test_complete_layout_and_first_issues(self):
        issued = []
        for name in _IMAGES:
            self.generate(name)
            issued.append(name)
            self.assertEqual(read_json(self.record), {"series": sorted(issued)})
        expected = {
            (series, filename)
            for series, images in _IMAGES.items()
            for filename in images
        }
        cards = self.all_cards()
        self.assertEqual(cards.keys(), expected)
        for card in cards.values():
            self.assertEqual(card["weight"], 1)
            self.assertNotIn("display_name", card)
        files = {
            p.as_posix()
            for p, data in self.snapshot(self.data).items()
            if data is not None
        }
        self.assertEqual(
            files,
            {"config/pool.json", "config/settings.json", "cards/issued_series.json"}
            | {f"cards/{name}/cards.json" for name in _IMAGES}
            | {f"cards/{name}/{image}" for name, image in expected},
        )

    def test_staged_config_types(self):
        self.generate(*_IMAGES)
        pool = read_json(self.config / "pool.json")
        self.assertEqual(pool.keys(), {"series"})
        self.assertEqual(pool["series"].keys(), {"alpha", "beta"})
        self.assertIs(pool["series"]["alpha"]["active"], True)
        self.assertIs(pool["series"]["beta"]["active"], False)
        settings = read_json(self.config / "settings.json")
        self.assertEqual(
            settings.keys(), {"daily_reset_utc_hour", "rarity_rates_bp", "ur_pity"}
        )
        self.assertIs(type(settings["daily_reset_utc_hour"]), int)
        groups = {
            "rarity_rates_bp": {"N", "R", "SR", "SSR", "UR"},
            "ur_pity": {"start_after_misses", "increase_per_miss_bp", "max_rate_bp"},
        }
        for group, keys in groups.items():
            self.assertEqual(settings[group].keys(), keys)
            for key in keys:
                self.assertIs(type(settings[group][key]), int, key)

    def test_rebuild_and_earlier_image(self):
        self.generate(*_IMAGES)
        before = self.snapshot(self.data)
        self.generate(*_IMAGES)
        self.assertEqual(self.snapshot(self.data), before)

        manifest = read_json(self.manifest)
        manifest["cards"][0].update(weight=3, display_name="星")
        self.manifest.write_text(json.dumps(manifest), encoding="utf-8")
        expected = self.all_cards()
        (self.target / "[N]a.png").write_bytes(_PNG)
        self.generate("alpha")
        actual = self.all_cards()
        new = actual.pop(("alpha", "[N]a.png"))
        self.assertEqual(actual, expected)
        self.assertEqual(new["id"], "1005")
        self.assertEqual(new["weight"], 1)
        self.assertNotIn("display_name", new)
        self.assertEqual(read_json(self.record), {"series": sorted(_IMAGES)})

    def test_inactive_id_conflict(self):
        self.generate(*_IMAGES)
        other = self.cards / "beta" / "cards.json"
        manifest = read_json(other)
        manifest["cards"][0]["id"] = read_json(self.manifest)["cards"][0]["id"]
        other.write_text(json.dumps(manifest), encoding="utf-8")
        (self.target / "[N]extra.png").write_bytes(_PNG)
        self.reject("INVALID_CARD_ID")

    def test_nfc_collision(self):
        self.generate(*_IMAGES)
        duplicate = self.target / "[UR]cafe\u0301.png"
        duplicate.write_bytes(_PNG)
        error = self.reject("Duplicate card name")
        self.assertIn("[N]café.png", error)
        self.assertIn(duplicate.name, error)

    def test_missing_published_image(self):
        self.generate(*_IMAGES)
        (self.target / "[R]b.png").unlink()
        self.reject("PUBLISHED_CARD_MISSING")

    def interrupt_manifest(self, series):
        replace = os.replace
        directory = self.cards / series

        def interrupt(source, destination):
            if destination == directory / "cards.json":
                raise OSError("interrupted manifest replacement")
            replace(source, destination)

        with (
            patch("os.replace", side_effect=interrupt),
            redirect_stderr(io.StringIO()) as err,
        ):
            status = self.tool["_main"]([str(directory)])
        self.assertNotEqual(status, 0)
        self.assertIn("interrupted manifest replacement", err.getvalue())

    def test_interrupted_update(self):
        self.generate(*_IMAGES)
        (self.target / "[N]extra.png").write_bytes(_PNG)
        before = self.snapshot(self.repo)
        self.interrupt_manifest("alpha")
        self.assertEqual(self.snapshot(self.repo), before)

    def test_unlisted_manifest_missing(self):
        self.generate(*_IMAGES)
        (self.cards / "gamma" / "cards.json").unlink()
        self.reject("PUBLISHED_MANIFEST_MISSING")

    def test_unrecorded_manifest(self):
        self.generate(*_IMAGES)
        self.record.write_text('{"series":["alpha","beta"]}', encoding="utf-8")
        self.reject("ISSUE_RECORD_MISMATCH")

    def test_interrupted_first_issue_blocks_retry(self):
        self.generate("alpha", "beta")
        self.assertEqual(read_json(self.record), {"series": ["alpha", "beta"]})
        before = self.snapshot(self.repo)
        self.interrupt_manifest("gamma")
        self.assertEqual(read_json(self.record), {"series": ["alpha", "beta", "gamma"]})
        # Only the record may have changed. No partial manifest or temp file.
        before[self.record.relative_to(self.repo)] = self.record.read_bytes()
        self.assertEqual(self.snapshot(self.repo), before)
        self.reject("PUBLISHED_MANIFEST_MISSING", "gamma")
        self.reject("PUBLISHED_MANIFEST_MISSING", "alpha")
