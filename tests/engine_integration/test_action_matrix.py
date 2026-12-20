"""TASK-0407. Compare all six E§1.2 paths against the same isolated inputs."""

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime

from engine_case import PLAYERS, EngineCase, request

REPLAY = "ALREADY_DREW_TODAY"
CONFIG = "CONFIG_ERROR"


class ActionMatrixTest(EngineCase):
    prepare_database = False

    def setUp(self):
        super().setUp()
        self.settings = self.data / "config/settings.json"
        self.pool = self.data / "config/pool.json"
        # Keep real subprocesses away from reset and give each series one possible first draw.
        settings = json.loads(self.settings.read_text())
        settings["daily_reset_utc_hour"] = (datetime.now(UTC).hour + 12) % 24
        settings["rarity_rates_bp"] = {"N": 10000, "R": 0, "SR": 0, "SSR": 0, "UR": 0}
        self.settings.write_text(json.dumps(settings))
        self.pool.write_text('{"series":{"first":{"active":true}}}')
        for series, ids in (("first", ("1", "2")), ("second", ("3", "4"))):
            directory = self.data / "cards" / series
            directory.mkdir()
            cards = []
            for number, rarity in zip(ids, ("N", "UR")):
                image = f"{number}.png"
                (directory / image).write_bytes(b"image")
                cards.append({"id": number, "name": f"card{number}", "rarity": rarity,
                              "weight": 1, "image_path": image})
            (directory / "cards.json").write_text(json.dumps({"series": series, "cards": cards}))

    def snapshot(self):
        # Read-only so that inspecting a failed operation cannot create a database.
        with closing(sqlite3.connect(self.db.as_uri() + "?mode=ro", uri=True)) as conn:
            return list(conn.iterdump()), conn.execute("PRAGMA journal_mode").fetchone()

    def migrate(self, count):
        result = self.response(request("migrate"), "migrate")
        self.assertEqual((result["schema_version"], result["applied_count"]), (1, count))

    def seed(self):
        self.migrate(1)
        result = self.response(request("draw"), "draw")
        self.assertEqual(result["card"]["id"], "1")
        self.card = result["card"]

    def check_existing(self, *, replay=REPLAY, profile=None, inventory=None, paths=None):
        result = self.response(request("draw"), "draw", replay, paths=paths)
        if replay == REPLAY:
            self.assertEqual(result["today_card"], self.card)
        result = self.response(request("profile"), "profile", profile, paths=paths)
        if profile is None:
            self.assertIs(result["stats"]["drew_today"], True)
            self.assertEqual(result["stats"]["total_draws"], 1)
        result = self.response(request("inventory"), "inventory", inventory, paths=paths)
        if inventory is None:
            self.assertEqual(result["total_items"], 1)
            card, = result["cards"]
            self.assertEqual({key: card[key] for key in self.card}, self.card)

    def test_ac1_ac2_multiple_requests_do_not_dispatch(self):
        for action in (*PLAYERS, "health", "migrate"):
            with self.subTest(action=action):
                # Even a valid first request must wait for the entire input.
                body = json.dumps(request(action)) + "\n" + json.dumps(request("migrate"))
                self.response(body.encode(), None, "INVALID_JSON")
                self.assertFalse(self.db.exists())

    def test_ac1_ac3_minimal_paths_and_missing_migrations(self):
        self.seed()
        self.sql.rename(self.root / "unavailable")
        for omitted in (True, False):
            with self.subTest(omitted=omitted):
                paths = self.paths.copy()
                if omitted:
                    del paths["MIGRATION_DIR"]
                code = CONFIG if omitted else "MIGRATION_ERROR"
                before = self.snapshot()
                self.check_existing(paths=paths)
                health = self.response(request("health"), "health", code, paths=paths)
                self.assertEqual(health["checks"]["migration_dir"], code)
                self.assertEqual(health["checks"]["card_refs"], "ok")
                self.response(request("migrate"), "migrate", code, paths=paths)
                self.assertEqual(self.snapshot(), before)
                user = "456" if omitted else "789"
                self.response(request("draw", user_id=user), "draw", paths=paths)

    def test_ac4_content_failures(self):
        self.seed()
        cards = self.data / "cards"
        # Each row changes one dependency. The second series is outside the pool.
        for path, replacement, check, code, existing in (
            (self.settings, "{}", "settings", CONFIG, {"replay": CONFIG, "profile": CONFIG}),
            (self.pool, None, "pool", "POOL_INVALID", {}),
            (self.pool, '{"series":{"gone":{"active":true}}}', "pool", "POOL_INVALID", {}),
            (self.pool, '{"series":{}}', "active_pool", "POOL_EMPTY", {}),
            (cards / "second/cards.json", "{}", "cards", CONFIG,
             {"replay": CONFIG, "inventory": CONFIG}),
            (cards / "first/1.png", None, "cards", CONFIG, {}),
        ):
            with self.subTest(path=path, replacement=replacement):
                original = path.read_bytes()
                try:
                    if replacement is None:
                        path.unlink()
                    else:
                        path.write_text(replacement)
                    before = self.snapshot()
                    self.check_existing(**existing)
                    self.response(request("draw", user_id="456"), "draw", code)
                    health = self.response(request("health"), "health", code)
                    self.assertEqual(health["checks"][check], code)
                    self.assertEqual(health["schema_version"], 1)
                    self.migrate(0)
                    self.assertEqual(self.snapshot(), before)
                finally:
                    path.write_bytes(original)

    def test_ac4_removed_series_then_missing_reference(self):
        self.seed()
        self.pool.write_text('{"series":{"second":{"active":true}}}')
        image = self.data / "cards/first/1.png"
        image.unlink()
        before = self.snapshot()
        self.check_existing()
        health = self.response(request("health"), "health", CONFIG)
        self.assertEqual(health["checks"]["cards"], CONFIG)
        self.assertEqual(self.snapshot(), before)
        new = self.response(request("draw", user_id="456"), "draw")
        self.assertEqual(new["card"]["id"], "3")

        # The remaining definitions are valid, but the saved ID can no longer resolve.
        manifest = image.parent / "cards.json"
        data = json.loads(manifest.read_text())
        data["cards"].pop(0)
        manifest.write_text(json.dumps(data))
        before = self.snapshot()
        missing = "CARD_NOT_FOUND"
        self.check_existing(replay=missing, inventory=missing)
        health = self.response(request("health"), "health", missing)
        self.assertEqual(health["checks"]["card_refs"], missing)
        self.assertEqual(health["checks"]["active_pool"], "ok")
        self.migrate(0)
        self.assertEqual(self.snapshot(), before)

    def test_ac5_missing_database_and_creation(self):
        for action in (*PLAYERS, "health"):
            with self.subTest(action=action):
                self.response(request(action), action, "DB_ERROR")
                self.assertFalse(self.db.exists())
        self.seed()
        self.check_existing()
        self.response(request("health"), "health")

    def check_incompatible(self, version, code):
        before = self.snapshot()
        for action in PLAYERS:
            with self.subTest(action=action, version=version):
                self.response(request(action), action, code)
                self.assertEqual(self.snapshot(), before)
        health = self.response(request("health"), "health", code)
        self.assertEqual(health["schema_version"], version)
        self.assertEqual(health["checks"]["schema"], code)
        self.assertEqual(health["checks"]["card_refs"], "skipped")
        self.assertEqual(health["checks"]["active_pool"], "ok")
        self.assertEqual(self.snapshot(), before)

    def test_ac5_old_current_and_newer_schema(self):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
        self.check_incompatible(0, "SCHEMA_OUTDATED")
        self.seed()
        before = self.snapshot()
        self.check_existing()
        health = self.response(request("health"), "health")
        self.assertEqual(health["schema_version"], 1)
        self.assertEqual(set(health["checks"].values()), {"ok"})
        self.migrate(0)
        self.assertEqual(self.snapshot(), before)

        self.upgrade_to_v3()
        self.check_incompatible(3, "SCHEMA_TOO_NEW")
        before = self.snapshot()
        self.response(request("migrate"), "migrate", "SCHEMA_TOO_NEW")
        self.assertEqual(self.snapshot(), before)
