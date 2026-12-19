"""Exercise the copied generator only against isolated staging trees."""

import io
import json
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

_ROOT = Path(__file__).resolve().parents[2]
_MIB = 1024 * 1024


class GenerationTest(unittest.TestCase):
    def setUp(self):
        self.repo = Path(self.enterContext(tempfile.TemporaryDirectory()))
        tools = self.repo / "tools"
        tools.mkdir()
        self.script = shutil.copy(_ROOT / "tools" / "build_cards_json.py", tools)
        fixture = _ROOT / "tests" / "fixtures" / "config" / "card_ranges.json"
        self.registry = Path(shutil.copy(fixture, tools))
        self.cards = self.repo / "staging" / "data" / "cards"
        self.target = self.cards / "alpha"
        self.target.mkdir(parents=True)
        self.record = self.cards / "issued_series.json"
        self.manifest = self.target / "cards.json"
        self.tool = runpy.run_path(self.script)
        self.prepare = self.tool["_prepare_series"]

    def image(self, filename, size=1):
        path = self.target / filename
        with path.open("wb") as stream:
            stream.truncate(size)
        return path

    def snapshot(self):
        return {
            path.relative_to(self.cards): path.read_bytes() if path.is_file() else None
            for path in self.cards.rglob("*")
        }

    def invoke(self, *args):
        return subprocess.run(
            [sys.executable, "-B", self.script, *args],
            cwd=self.repo,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )

    def stage(self, manifest, record):
        # Simulate input from a previous release. The generator must not write.
        self.manifest.write_text(json.dumps(manifest), encoding="utf-8")
        self.record.write_text(json.dumps(record), encoding="utf-8")

    def test_cli_one_staged_directory_only(self):
        self.image("[N]one.png")
        before = self.snapshot()
        result = self.invoke(self.target.relative_to(self.repo))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.snapshot(), before)
        for args in ((), (self.target, "1000"), ("--start-id", "1", self.target)):
            with self.subTest(args=args):
                self.assertEqual(self.invoke(*args).returncode, 2)
        for name, message in (
            ("unknown", "CARD_RANGE_NOT_FOUND"),
            ("INVALID", "Invalid series"),
        ):
            directory = self.cards / name
            directory.mkdir()
            result = self.invoke(directory)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(message, result.stderr)
        outside = self.repo / "data" / "cards" / "alpha"
        outside.mkdir(parents=True)
        self.assertNotEqual(self.invoke(outside).returncode, 0)

    def test_image_fields_and_extensions(self):
        for filename in ("[SR]a.b.jpeg", "[R]B.jpg", "[N]星.png"):
            self.image(filename)
        manifest, _ = self.prepare(self.target)
        self.assertEqual(manifest["series"], "alpha")
        self.assertEqual(
            [(c["rarity"], c["name"], c["image_path"]) for c in manifest["cards"]],
            [
                ("N", "星", "[N]星.png"),
                ("R", "B", "[R]B.jpg"),
                ("SR", "a.b", "[SR]a.b.jpeg"),
            ],
        )

    def test_invalid_images(self):
        for name in ("[n]a.png", "[X]a.png", "Naaa.png", "[N].jpg", "[N]a.gif", "[R]a"):
            with self.subTest(name=name):
                path = self.image(name)
                with self.assertRaises(ValueError) as error:
                    self.prepare(self.target)
                self.assertIn(name, str(error.exception))
                path.unlink()

    def test_uppercase_extensions_list_renames_without_writes(self):
        self.image("[N]a.JPG")
        self.image("[R]b.PnG")
        before = self.snapshot()
        result = self.invoke(self.target)
        self.assertNotEqual(result.returncode, 0)
        for message in ("Rename [N]a.JPG to [N]a.jpg", "Rename [R]b.PnG to [R]b.png"):
            self.assertIn(message, result.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_all_nfc_name_collisions(self):
        names = ("[N]café.jpg", "[R]cafe\u0301.png", "[SR]a.jpeg", "[UR]a.jpg")
        for name in names:
            self.image(name)
        with self.assertRaisesRegex(ValueError, "Duplicate card name") as error:
            self.prepare(self.target)
        for name in names:
            self.assertIn(name, str(error.exception))

    def test_names_are_scoped_to_series(self):
        self.image("[N]same.png")
        other = self.cards / "beta"
        other.mkdir()
        (other / "[UR]same.jpg").touch()
        for directory in (self.target, other):
            manifest, _ = self.prepare(directory)
            self.assertEqual(manifest["cards"][0]["name"], "same")

    def check_image_sizes(self, filename):
        self.assertEqual(self.tool["MAX_CARD_IMAGE_BYTES"], 20 * _MIB)
        for size in (2 * _MIB, 2 * _MIB + 1, 20 * _MIB):
            with self.subTest(size=size):
                self.image(filename, size)
                with redirect_stderr(io.StringIO()) as stderr:
                    self.prepare(self.target)
                warning = stderr.getvalue()
                if size > 2 * _MIB:
                    self.assertIn("Warning", warning)
                    self.assertIn(filename, warning)
                else:
                    self.assertEqual(warning, "")
        self.image(filename, 20 * _MIB + 1)
        with self.assertRaisesRegex(ValueError, "exceeds"):
            self.prepare(self.target)

    def test_new_image_sizes(self):
        self.check_image_sizes("[R]new.png")

    def test_published_image_sizes(self):
        self.image("[SR]old.png")
        self.stage(*self.prepare(self.target))
        self.image("[N]small.png")
        self.check_image_sizes("[SR]old.png")

    def test_first_issue_and_recorded_update_without_writes(self):
        self.image("[N]first.jpg")
        before = self.snapshot()
        manifest, record = self.prepare(self.target)
        self.assertEqual(record, {"series": ["alpha"]})
        self.assertEqual(manifest["cards"][0]["id"], "1000")
        self.assertEqual(self.snapshot(), before)
        self.stage(manifest, record)
        before = self.snapshot()
        self.assertEqual(self.prepare(self.target), (manifest, record))
        self.assertEqual(self.snapshot(), before)

    def test_recorded_without_manifest(self):
        self.image("[N]first.jpg")
        self.record.write_text('{"series":["alpha"]}', encoding="utf-8")
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "PUBLISHED_MANIFEST_MISSING"):
            self.prepare(self.target)
        self.assertEqual(self.snapshot(), before)

    def test_manifest_without_series_in_record(self):
        self.image("[N]first.jpg")
        manifest, _ = self.prepare(self.target)
        self.stage(manifest, {"series": []})
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "ISSUE_RECORD_MISMATCH"):
            self.prepare(self.target)
        self.assertEqual(self.snapshot(), before)

    def test_missing_or_renamed_published_image(self):
        original = self.image("[R]Name.jpg")
        self.stage(*self.prepare(self.target))
        original.unlink()
        for substitute in (
            None,
            "[R]name.jpg",
            "[N]Name.jpg",
            "[R]Name.png",
            "[R]Name.JPG",
        ):
            with self.subTest(substitute=substitute):
                if substitute:
                    self.image(substitute)
                before = self.snapshot()
                with self.assertRaisesRegex(ValueError, "PUBLISHED_CARD_MISSING"):
                    self.prepare(self.target)
                self.assertEqual(self.snapshot(), before)
                if substitute:
                    (self.target / substitute).unlink()

    def test_nfc_equivalent_rename_does_not_preserve_identity(self):
        original = self.image("[R]café.png")
        self.stage(*self.prepare(self.target))
        original.unlink()
        self.image("[R]cafe\u0301.png")
        with self.assertRaisesRegex(ValueError, "PUBLISHED_CARD_MISSING"):
            self.prepare(self.target)

    def test_reject_inconsistent_published_card(self):
        self.image("[R]original.jpg")
        manifest, record = self.prepare(self.target)
        for field, value in (("rarity", "SR"), ("id", "001"), ("weight", True)):
            with self.subTest(field=field):
                edited = {**manifest["cards"][0], field: value}
                self.stage({"series": "alpha", "cards": [edited]}, record)
                before = self.snapshot()
                with self.assertRaises(ValueError):
                    self.prepare(self.target)
                self.assertEqual(self.snapshot(), before)

    def test_edited_metadata_and_ids_survive_earlier_insert(self):
        self.image("[SR]old.jpg")
        self.image("[UR]rare.jpg")
        manifest, record = self.prepare(self.target)
        first, second = manifest["cards"]
        first.update(weight=10000, display_name="new")
        second["weight"] = 3
        self.stage(manifest, record)
        self.image("[N]new.png")
        before = self.snapshot()
        updated, issued = self.prepare(self.target)
        self.assertEqual(issued, record)
        self.assertEqual(updated["cards"][:2], [first, second])
        self.assertNotIn("display_name", updated["cards"][1])
        self.assertEqual(
            updated["cards"][2],
            {
                "id": "1002",
                "rarity": "N",
                "image_path": "[N]new.png",
                "name": "new",
                "weight": 1,
            },
        )
        self.assertEqual(self.snapshot(), before)

    def test_stable_order_and_smallest_free_ids(self):
        self.image("[N]first.png")
        self.image("[N]last.png")
        original, record = self.prepare(self.target)
        original["cards"][1]["id"] = "1099"
        self.stage(original, record)
        # NFC puts decomposed é after z. Keep the actual spelling in image_path.
        expected = [
            "[N]z.jpg",
            "[N]e\u0301.png",
            "[R]r.png",
            "[SR]s.png",
            "[SSR]ss.png",
            "[UR]u.png",
        ]
        for name in reversed(expected):
            self.image(name)
        entries = list(self.target.iterdir())
        with patch.object(Path, "iterdir", return_value=iter(entries)):
            result = self.prepare(self.target)
        with patch.object(Path, "iterdir", return_value=reversed(entries)):
            self.assertEqual(self.prepare(self.target), result)
        cards = result[0]["cards"]
        self.assertEqual(cards[:2], original["cards"])
        self.assertEqual([c["image_path"] for c in cards[2:]], expected)
        self.assertEqual(
            [c["id"] for c in cards[2:]], [str(i) for i in range(1001, 1007)]
        )
        self.stage(*result)
        self.assertEqual(self.prepare(self.target), result)

    def test_range_exhaustion(self):
        registry = json.loads(self.registry.read_text(encoding="utf-8"))
        registry["alpha"]["reserved_count"] = 1
        self.registry.write_text(json.dumps(registry), encoding="utf-8")
        self.image("[R]only.png")
        self.stage(*self.prepare(self.target))
        self.image("[N]extra.jpg")
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "CARD_ID_RANGE_EXHAUSTED"):
            self.prepare(self.target)
        self.assertEqual(self.snapshot(), before)

    def test_extend_issued_in_byte_order_and_repeat(self):
        other = self.cards / "beta"
        other.mkdir()
        (other / "[R]other.png").touch()
        manifest, record = self.prepare(other)
        (other / "cards.json").write_text(json.dumps(manifest), encoding="utf-8")
        self.record.write_text(json.dumps(record), encoding="utf-8")
        self.image("[N]one.png")
        before = self.snapshot()
        result = self.prepare(self.target)
        self.assertEqual(result[1], {"series": ["alpha", "beta"]})
        self.assertEqual(self.snapshot(), before)
        self.stage(*result)
        self.assertEqual(self.prepare(self.target), result)

    def test_missing_or_invalid_record_with_manifest(self):
        self.image("[N]one.jpg")
        manifest, _ = self.prepare(self.target)
        self.manifest.write_text(json.dumps(manifest), encoding="utf-8")
        for raw in (
            None,
            "{",
            "[]",
            "{}",
            '{"series":"alpha"}',
            '{"series":[1]}',
            '{"series":["alpha","A"]}',
            '{"series":["alpha","alpha"]}',
            '{"series":["beta","alpha"]}',
            '{"series":[],"series":["alpha"]}',
        ):
            with self.subTest(raw=raw):
                if raw is not None:
                    self.record.write_text(raw, encoding="utf-8")
                before = self.snapshot()
                with self.assertRaisesRegex(ValueError, "ISSUE_RECORD_MISMATCH"):
                    self.prepare(self.target)
                self.assertEqual(self.snapshot(), before)

    def test_missing_record_with_other_manifest_is_not_fresh(self):
        other = self.cards / "beta"
        other.mkdir()
        (other / "cards.json").write_text(
            '{"series":"beta","cards":[]}', encoding="utf-8"
        )
        self.image("[N]one.png")
        with self.assertRaisesRegex(ValueError, "ISSUE_RECORD_MISMATCH"):
            self.prepare(self.target)
        self.assertFalse(self.record.exists())
