"""TASK-0404. Full health responses from the production engine (E§4.4, §12.2)."""

import json
import shutil
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

from engine_case import EngineCase, PREPARE, request


class HealthTest(EngineCase):
    def setUp(self):
        super().setUp()
        self.settings = self.data / "config/settings.json"
        settings = json.loads(self.settings.read_text())
        # Only pity makes UR reachable.
        settings["rarity_rates_bp"] = dict(N=10000, R=0, SR=0, SSR=0, UR=0)
        self.settings.write_text(json.dumps(settings))
        self.pool = self.data / "config/pool.json"
        self.pool.write_text('{"series":{"live":{"active":true},"old":{"active":false}}}')
        self.series("live", {"1": "N", "2": "UR"})
        self.series("old", {"3": "N", "4": "N", "5": "N"})

        # 3 is inventory-only, 4 history-only, 5 shared. Include a second player.
        with closing(sqlite3.connect(self.db)) as conn:
            conn.executescript("""
                INSERT INTO users(user_id, created_at, updated_at) VALUES
                    ('123', '2026-01-01T10:00:00Z', '2026-01-01T10:00:00Z'),
                    ('456', '2026-01-01T10:00:00Z', '2026-01-01T10:00:00Z');
                INSERT INTO inventory VALUES
                    ('123', '3', '2026-01-01T10:00:00Z'),
                    ('456', '5', '2026-01-01T10:00:00Z');
                INSERT INTO draw_history(user_id, card_id, card_name, series, rarity,
                    draw_day, drawn_at, ur_rate_bp, non_ur_streak_before, is_new) VALUES
                    ('123','5','card5','old','N','2026-01-01','2026-01-01T10:00:00Z',0,0,1),
                    ('456','4','card4','old','N','2026-01-01','2026-01-01T10:00:00Z',0,0,1);
            """)

    def series(self, name, rarities):
        directory = self.data / "cards" / name
        directory.mkdir()
        cards = []
        for number, rarity in rarities.items():
            image = f"{number}.png"
            (directory / image).write_bytes(b"image")
            cards.append(dict(id=number, name=f"card{number}", rarity=rarity,
                              weight=1, image_path=image))
        (directory / "cards.json").write_text(json.dumps(dict(series=name, cards=cards)))

    @staticmethod
    def omit(data, series, number):
        path = data / "cards" / series / "cards.json"
        manifest = json.loads(path.read_text())
        manifest["cards"] = [c for c in manifest["cards"] if c["id"] != number]
        path.write_text(json.dumps(manifest))

    def snapshot(self, paths):
        db = Path(paths["DB_PATH"])
        state = None
        if db.exists():
            with closing(sqlite3.connect(db)) as conn:
                state = list(conn.iterdump()), conn.execute("PRAGMA journal_mode").fetchone()
        files = {p: p.read_bytes() for root in (self.data, self.sql, self.root / "staging")
                 for p in root.rglob("*") if p.is_file()}
        return state, files

    def health(self, error=None, *, version=1, paths=None, **changes):
        paths = {**self.paths, **(paths or {})}
        before = self.snapshot(paths)
        result = self.response(request("health"), "health", error, paths=paths)
        self.assertEqual(self.snapshot(paths), before)
        expected = dict.fromkeys(("database", "schema", "migration_dir", "settings",
                                  "pool", "cards", "card_refs", "active_pool"), "ok")
        expected.update(changes)
        self.assertEqual(result["checks"], expected)
        self.assertEqual(result["schema_version"], version)
        self.assertTrue(expected.keys().isdisjoint(result))

    def test_ac1_success_and_request_errors(self):
        self.health()
        for fields, code in [({"user_id": "123"}, "INVALID_ARGUMENT"),
                             ({"protocol_version": 2}, "UNSUPPORTED_PROTOCOL_VERSION")]:
            result = self.response(request("health", **fields), "health", code, paths={})
            self.assertNotIn("checks", result)
            self.assertNotIn("schema_version", result)

    def test_ac2_database_failure_preserves_readable_version(self):
        missing = self.root / "missing.db"
        self.health("DB_ERROR", paths={"DB_PATH": str(missing)}, version=None,
                    database="DB_ERROR", schema="skipped", card_refs="skipped")
        self.assertFalse(missing.exists())
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("PRAGMA journal_mode=DELETE")
        self.health("DB_ERROR", database="DB_ERROR", card_refs="skipped")

    def test_ac2_schema_and_independent_content(self):
        old = self.root / "old.db"
        with closing(sqlite3.connect(old)) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
        self.health("SCHEMA_OUTDATED", paths={"DB_PATH": str(old)}, version=0,
                    schema="SCHEMA_OUTDATED", card_refs="skipped")
        (self.sql / "002_future.sql").write_bytes(b"CREATE TABLE future(id INTEGER);\n")
        subprocess.run([PREPARE, "--next-version"], cwd=self.root, env=self.paths,
                       check=True, timeout=15)
        self.pool.unlink()
        self.health("SCHEMA_TOO_NEW", version=2, schema="SCHEMA_TOO_NEW",
                    pool="POOL_INVALID", card_refs="skipped", active_pool="skipped")

    def test_ac3_paths_and_independent_settings(self):
        gone = str(self.root / "gone")
        self.health("CONFIG_ERROR", paths={"DATA_DIR": gone}, settings="CONFIG_ERROR",
                    pool="skipped", cards="skipped", card_refs="skipped", active_pool="skipped")
        self.settings.write_text("{}")
        self.health("CONFIG_ERROR", settings="CONFIG_ERROR", active_pool="skipped")
        self.pool.write_text('{"series":{"missing":{"active":false}}}')
        self.health("MIGRATION_ERROR", paths={"MIGRATION_DIR": gone},
                    migration_dir="MIGRATION_ERROR", settings="CONFIG_ERROR",
                    pool="POOL_INVALID", active_pool="skipped")

    def test_ac3_all_images_and_metadata(self):
        image = self.data / "cards/old/3.png"
        image.unlink()
        self.health("CONFIG_ERROR", cards="CONFIG_ERROR", card_refs="skipped",
                    active_pool="skipped")
        self.pool.write_text('{"series":{"live":{"active":true}}}')
        self.health("CONFIG_ERROR", cards="CONFIG_ERROR", card_refs="skipped",
                    active_pool="skipped")
        image.write_bytes(b"image")
        (self.data / "cards/live/cards.json").write_text("{}")
        self.health("CONFIG_ERROR", cards="CONFIG_ERROR", card_refs="skipped",
                    active_pool="skipped")
        self.pool.unlink()
        self.health("POOL_INVALID", pool="POOL_INVALID", cards="CONFIG_ERROR",
                    card_refs="skipped", active_pool="skipped")

    def test_ac3_active_pool_coverage(self):
        self.omit(self.data, "live", "2")
        self.health("POOL_INVALID", active_pool="POOL_INVALID")
        self.pool.write_text('{"series":{}}')
        self.health("POOL_EMPTY", active_pool="POOL_EMPTY")

    def test_ac4_inventory_history_and_shared_references(self):
        manifest = self.data / "cards/old/cards.json"
        original = manifest.read_bytes()
        self.pool.write_text('{"series":{"live":{"active":true}}}')
        self.health()
        for number in ("3", "4", "5"):
            with self.subTest(number=number):
                self.omit(self.data, "old", number)
                self.health("CARD_NOT_FOUND", card_refs="CARD_NOT_FOUND")
                manifest.write_bytes(original)

    def test_ac4_pool_and_reference_failures(self):
        self.pool.write_text('{"series":{"absent":{"active":false}}}')
        self.health("POOL_INVALID", pool="POOL_INVALID", active_pool="skipped")
        self.omit(self.data, "old", "4")
        self.health("POOL_INVALID", pool="POOL_INVALID", card_refs="CARD_NOT_FOUND",
                    active_pool="skipped")
        self.pool.write_text('{"series":{}}')
        self.health("CARD_NOT_FOUND", card_refs="CARD_NOT_FOUND", active_pool="POOL_EMPTY")

    def test_ac4_query_failure_is_local(self):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("DROP TABLE inventory")
        self.health("DB_ERROR", card_refs="DB_ERROR")

    def test_ac5_staging_and_restore(self):
        staging = shutil.copytree(self.data, self.root / "staging/data")
        candidate = {"DATA_DIR": str(staging)}
        self.omit(staging, "old", "4")
        (staging / "cards/old/4.png").unlink()
        self.health()
        self.health("CARD_NOT_FOUND", paths=candidate, card_refs="CARD_NOT_FOUND")
        shutil.copy(self.data / "cards/old/cards.json", staging / "cards/old")
        self.health("CONFIG_ERROR", paths=candidate, cards="CONFIG_ERROR",
                    card_refs="skipped", active_pool="skipped")
        shutil.copy(self.data / "cards/old/4.png", staging / "cards/old")
        self.health(paths=candidate)
