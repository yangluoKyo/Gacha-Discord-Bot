"""Exercise the copied generator only against isolated staging trees."""

import io
import json
import os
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


class StagedSeriesCase(unittest.TestCase):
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

    def snapshot(self, root=None):
        root = root or self.cards
        return {
            path.relative_to(root): path.read_bytes() if path.is_file() else None
            for path in root.rglob("*")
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
        # Simulate input from a previous release.
        self.manifest.write_text(json.dumps(manifest), encoding="utf-8")
        self.record.write_text(json.dumps(record), encoding="utf-8")


class GenerationTest(StagedSeriesCase):
    def test_cli_one_staged_directory_only(self):
        self.image("[N]one.png")
        expected, record = self.prepare(self.target)
        result = self.invoke(self.target.relative_to(self.repo))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(self.manifest.read_bytes()), expected)
        self.assertEqual(json.loads(self.record.read_bytes()), record)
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


class ManifestWriteTest(StagedSeriesCase):
    def setUp(self):
        super().setUp()
        self.image("[N]one.png")
        self.main = self.tool["_main"]
        self.other = self.cards / "beta"
        self.other_manifest = self.other / "cards.json"

    def stage_other(self):
        self.other.mkdir()
        (self.other / "[R]two.jpg").touch()
        manifest, record = self.prepare(self.other)
        self.other_manifest.write_text(json.dumps(manifest), encoding="utf-8")
        self.record.write_text(json.dumps(record), encoding="utf-8")
        return manifest

    def reject_cli(self, message):
        before = self.snapshot()
        result = self.invoke(self.target)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)
        self.assertEqual(self.snapshot(), before)

    def reject_in_process(self, message):
        with redirect_stderr(io.StringIO()) as stderr:
            self.assertNotEqual(self.main([str(self.target)]), 0)
        self.assertIn(message, stderr.getvalue())

    def reject_candidate(self, manifest, record, message):
        before = self.snapshot()
        with (
            patch.dict(
                self.main.__globals__, {"_prepare_series": lambda _: (manifest, record)}
            ),
            patch("os.replace") as replace,
        ):
            self.reject_in_process(message)
            replace.assert_not_called()
        self.assertEqual(self.snapshot(), before)

    def test_conflict_outside_active_pool(self):
        manifest = self.stage_other()
        manifest["cards"][0]["id"] = "1000"
        self.other_manifest.write_text(json.dumps(manifest), encoding="utf-8")
        config = self.cards.parent / "config"
        config.mkdir()
        fixture = _ROOT / "tests" / "fixtures" / "config" / "pool.json"
        pool = Path(shutil.copy(fixture, config))
        self.reject_cli("INVALID_CARD_ID")  # beta is inactive.
        pool.write_text('{"series":{"alpha":{"active":true}}}', encoding="utf-8")
        self.reject_cli("INVALID_CARD_ID")  # beta is absent.

    def test_invalid_old_and_new_ids(self):
        self.image("[R]two.jpg")
        manifest, record = self.prepare(self.target)
        for number in ("0", "001", "abc", 1001, "999", "1100", "1000"):
            with self.subTest(number=number):
                manifest["cards"][1]["id"] = number
                self.reject_candidate(manifest, record, "INVALID_CARD_ID")
                self.stage(manifest, record)
                self.reject_cli("INVALID_CARD_ID")
                self.manifest.unlink()
                self.record.unlink()

    def test_range_errors_before_write(self):
        self.stage_other()
        registry = json.loads(self.registry.read_bytes())
        beta = registry.pop("beta")
        self.registry.write_text(json.dumps(registry), encoding="utf-8")
        self.reject_cli("CARD_RANGE_NOT_FOUND")
        registry["beta"] = {**beta, "start_id": 1099}
        self.registry.write_text(json.dumps(registry), encoding="utf-8")
        self.reject_cli("CARD_ID_RANGE_OVERLAP")
        registry["beta"] = beta
        registry["alpha"]["reserved_count"] = 1
        self.registry.write_text(json.dumps(registry), encoding="utf-8")
        self.image("[R]extra.jpg")
        self.reject_cli("CARD_ID_RANGE_EXHAUSTED")

    def test_card_title_fits_discord_embed_limit(self):
        # "[N] " plus the display text must stay within 256 UTF-16 code units.
        manifest, record = self.prepare(self.target)
        card = manifest["cards"][0]
        for text in ("a" * 252, "星" * 252, "🐕" * 126):
            with self.subTest(length=len(text)):
                self.stage({**manifest, "cards": [{**card, "display_name": text}]}, record)
                self.prepare(self.target)
                self.assertEqual(self.invoke(self.target).returncode, 0)
        for text in ("a" * 253, "🐕" * 126 + "a"):
            with self.subTest(length=len(text)):
                self.stage({**manifest, "cards": [{**card, "display_name": text}]}, record)
                with self.assertRaisesRegex(ValueError, "CARD_TITLE_TOO_LONG: 1000"):
                    self.prepare(self.target)
                self.reject_cli("CARD_TITLE_TOO_LONG")
        self.stage(manifest, record)
        self.reject_candidate(
            {**manifest, "cards": [{**card, "display_name": "a" * 253}]},
            record, "CARD_TITLE_TOO_LONG",
        )

    def test_identity_and_metadata_cannot_change(self):
        manifest, record = self.prepare(self.target)
        original = manifest["cards"][0]
        original.update(weight=3, display_name="original")
        self.stage(manifest, record)
        for edits in (
            {"id": "1001"},
            {"name": "other", "image_path": "[N]other.png"},
            {"rarity": "R", "image_path": "[R]one.png"},
            {"weight": 1},
            {"display_name": "changed"},
        ):
            with self.subTest(edits=edits):
                changed = {**manifest, "cards": [{**original, **edits}]}
                self.reject_candidate(changed, record, "Changed published card")
        del original["display_name"]
        self.reject_candidate(manifest, record, "Changed published card")
        self.reject_candidate({**manifest, "cards": []}, record, "Changed published")
        self.reject_candidate({**manifest, "series": "beta"}, record, "Invalid")
        self.reject_candidate(manifest, {"series": []}, "ISSUE_RECORD_MISMATCH")

    def test_candidate_fields_paths_and_weights(self):
        manifest, record = self.prepare(self.target)
        original = manifest["cards"][0]
        for invalid in (
            {"name": ""},
            {"name": 1},
            {"rarity": "X"},
            {"display_name": None},
            {"image_path": "/[N]one.png"},
            {"image_path": r"C:\[N]one.png"},
            {"image_path": "../[N]one.png"},
            {"image_path": "[N]a..b.png", "name": "a..b"},
            *({"weight": w} for w in (0, 10001, 1.0, True, "1", None)),
        ):
            with self.subTest(invalid=invalid):
                candidate = {**manifest, "cards": [{**original, **invalid}]}
                self.reject_candidate(candidate, record, "Invalid")
        renamed = {**original, "image_path": "[N]two.png", "name": "two"}
        self.reject_candidate(
            {**manifest, "cards": [renamed]}, record, "does not match"
        )
        for field in original:
            with self.subTest(missing=field):
                card = original.copy()
                del card[field]
                reason = "INVALID_CARD_ID" if field == "id" else "Invalid"
                self.reject_candidate({**manifest, "cards": [card]}, record, reason)
        for invalid in ({}, {"series": "alpha", "cards": {}}, {"cards": [1]}):
            self.reject_candidate(invalid, record, "Invalid candidate")

    def test_weights_and_repeat_generation(self):
        for name in ("[N]two.jpg", "[N]three.png", "[SR]four.png"):
            self.image(name)
        manifest, record = self.prepare(self.target)
        for card, weight in zip(manifest["cards"], (1, 1, 3, 10000), strict=True):
            card["weight"] = weight
        manifest["cards"][0]["display_name"] = "星"
        self.stage(manifest, record)
        before = self.record.read_bytes()
        for _ in range(2):
            result = self.invoke(self.target)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(self.manifest.read_bytes()), manifest)
            self.assertEqual(self.record.read_bytes(), before)

    def test_validation_failure_never_writes(self):
        bad = self.image("[X]bad.jpg")
        self.reject_cli("Invalid image filename")
        bad.unlink()
        self.stage(*self.prepare(self.target))
        bad = self.image("[X]bad.jpg")
        self.reject_cli("Invalid image filename")
        bad.unlink()
        (self.target / "[N]one.png").unlink()
        self.reject_cli("PUBLISHED_CARD_MISSING")

    def test_other_manifest_record_consistency(self):
        self.stage(*self.prepare(self.target))
        self.stage_other()
        self.record.write_text('{"series":["alpha"]}', encoding="utf-8")
        self.reject_cli("ISSUE_RECORD_MISMATCH")
        self.record.write_text('{"series":["alpha","beta"]}', encoding="utf-8")
        self.other_manifest.unlink()
        self.reject_cli("PUBLISHED_MANIFEST_MISSING")
        (self.other / "[R]two.jpg").unlink()
        self.other.rmdir()
        self.reject_cli("PUBLISHED_MANIFEST_MISSING")

    def test_other_manifest_fields_and_duplicate_ids(self):
        other = self.stage_other()
        card = other["cards"][0]
        for malformed, message in (
            ([{**card, "weight": True}], "Invalid weight"),
            ([{**card, "id": "1099"}], "INVALID_CARD_ID"),
            (
                [card, {**card, "name": "new", "image_path": "[R]new.jpg"}],
                "INVALID_CARD_ID",
            ),
        ):
            with self.subTest(cards=malformed):
                data = {**other, "cards": malformed}
                self.other_manifest.write_text(json.dumps(data), encoding="utf-8")
                self.reject_cli(message)

    def test_missing_target_directory(self):
        self.record.write_text('{"series":["alpha"]}', encoding="utf-8")
        (self.target / "[N]one.png").unlink()
        self.target.rmdir()
        self.reject_cli("PUBLISHED_MANIFEST_MISSING")

    def test_atomic_order_and_scope(self):
        self.stage_other()
        runtime = self.repo / "data"
        shutil.copytree(self.cards.parent, runtime)
        sentinel = runtime / "cards" / "beta" / "cards.json"
        sentinel.write_bytes(b"not valid staged input")
        runtime_before = self.snapshot(runtime)
        before = self.snapshot()
        expected, record = self.prepare(self.target)
        replace = os.replace
        calls = []

        def trace(source, destination):
            self.assertEqual(source.parent, destination.parent)
            self.assertNotEqual(source, destination)
            calls.append((destination, json.loads(source.read_bytes())))
            replace(source, destination)

        with patch("os.replace", side_effect=trace):
            self.assertEqual(self.main([str(self.target)]), 0)
            self.assertEqual(calls, [(self.record, record), (self.manifest, expected)])
            calls.clear()
            self.assertEqual(self.main([str(self.target)]), 0)
            self.assertEqual(calls, [(self.manifest, expected)])
        self.assertEqual(json.loads(self.manifest.read_bytes()), expected)
        self.assertEqual(json.loads(self.record.read_bytes()), record)
        self.assertEqual(self.snapshot(runtime), runtime_before)
        after = self.snapshot()
        del after[self.manifest.relative_to(self.cards)]
        del after[self.record.relative_to(self.cards)]
        del before[self.record.relative_to(self.cards)]
        self.assertEqual(after, before)

    def run_main(self, directory):
        with redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(self.main([str(directory)]), 0, stderr.getvalue())

    @unittest.skipUnless(os.name == "posix", "POSIX permission bits only")
    def test_written_files_keep_readable_mode(self):
        # The service account must be able to read staged content (C§8.2).
        self.addCleanup(os.umask, os.umask(0o022))
        self.run_main(self.target)
        for path in (self.record, self.manifest):
            self.assertEqual(path.stat().st_mode & 0o777, 0o644, path)
        # Replacements keep the existing mode. New files follow the umask.
        os.umask(0o077)
        self.manifest.chmod(0o640)
        self.record.chmod(0o640)
        self.image("[R]extra.jpg")
        self.run_main(self.target)
        self.other.mkdir()
        (self.other / "[R]two.jpg").touch()
        self.run_main(self.other)
        for path in (self.manifest, self.record):
            self.assertEqual(path.stat().st_mode & 0o777, 0o640, path)
        self.assertEqual(self.other_manifest.stat().st_mode & 0o777, 0o600)

    def test_first_replace_failure(self):
        self.stage_other()
        before = self.snapshot()
        with patch("os.replace", side_effect=OSError("record failed")) as replace:
            self.reject_in_process("record failed")
            self.assertEqual(replace.call_count, 1)
            self.assertEqual(replace.call_args.args[1], self.record)
        self.assertEqual(self.snapshot(), before)

    def test_existing_manifest_write_interruption(self):
        self.stage(*self.prepare(self.target))
        self.image("[R]extra.jpg")
        before = self.snapshot()
        with patch("os.replace", side_effect=OSError("replace failed")):
            self.reject_in_process("replace failed")
        self.assertEqual(self.snapshot(), before)
        with patch("tempfile.NamedTemporaryFile", side_effect=self.short_writer()):
            self.reject_in_process("Incomplete write")
        self.assertEqual(self.snapshot(), before)

    def short_writer(self):
        create = tempfile.NamedTemporaryFile

        def create_stream(**kwargs):
            stream = create(**kwargs)
            if kwargs["dir"] == self.target:
                write = stream.write
                stream.write = lambda data: write(data[:3])
            return stream

        return create_stream

    def check_interrupted_first_issue(self, message):
        before = self.snapshot()
        self.reject_in_process(message)
        self.assertEqual(json.loads(self.record.read_bytes()), {"series": ["alpha"]})
        after = self.snapshot()
        del after[self.record.relative_to(self.cards)]
        self.assertEqual(after, before)

    def test_second_write_failure_blocks_retry(self):
        with patch("tempfile.NamedTemporaryFile", side_effect=self.short_writer()):
            self.check_interrupted_first_issue("Incomplete write")
        self.reject_cli("PUBLISHED_MANIFEST_MISSING")

    def test_second_replace_failure_blocks_retry(self):
        replace = os.replace

        def fail_manifest(source, destination):
            if destination == self.manifest:
                raise OSError("manifest failed")
            replace(source, destination)

        with patch("os.replace", side_effect=fail_manifest):
            self.check_interrupted_first_issue("manifest failed")
        self.reject_cli("PUBLISHED_MANIFEST_MISSING")
