"""TASK-0401. Query the production engine after controlled draws in a private DB."""

import json
import sqlite3
import subprocess
from contextlib import closing
from datetime import datetime, timedelta, timezone

from engine_case import BUILD, PREPARE, SUFFIX, EngineCase, request


class ProfileTest(EngineCase):
    def setUp(self):
        super().setUp()
        self.conn = self.enterContext(closing(sqlite3.connect(self.db, isolation_level=None)))
        self.settings = self.data / "config/settings.json"
        self.pool = self.data / "config/pool.json"
        self.config = json.loads(self.settings.read_text())
        self.query_paths = {k: v for k, v in self.paths.items() if k != "MIGRATION_DIR"}

    def snapshot(self):
        return [self.conn.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
                for table in ("users", "inventory", "draw_history", "schema_migrations")]

    def check_profile(self, user, total, unique, ur, streak, rate, today):
        before = self.snapshot()
        result = self.response(request("profile", user_id=user), "profile", paths=self.query_paths)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(result["user_id"], user)
        expected = dict(total_draws=total, unique_cards=unique, unique_ur_cards=ur,
                        non_ur_streak=streak, current_ur_rate_bp=rate, drew_today=today)
        self.assertEqual(result["stats"], expected)
        for field, value in expected.items():
            self.assertIs(type(result["stats"][field]), type(value), field)

    def prepare_draws(self):
        # Keep the production profile clock well away from the configured reset.
        now = datetime.now(timezone.utc)
        self.reset = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=12)
        self.config["daily_reset_utc_hour"] = self.reset.hour
        self.config["rarity_rates_bp"] = dict(N=9750, R=0, SR=0, SSR=0, UR=250)
        self.config["ur_pity"]["start_after_misses"] = 1
        self.settings.write_text(json.dumps(self.config))
        self.pool.write_text('{"series":{"live":{"active":true}}}')
        live = self.data / "cards/live"
        live.mkdir()
        cards = []
        for card_id, rarity in (("1", "N"), ("2", "UR"), ("3", "UR"), ("4", "UR")):
            image = f"{card_id}.png"
            (live / image).write_bytes(b"image")
            cards.append(dict(id=card_id, name=f"card{card_id}", rarity=rarity,
                              weight=1, image_path=image))
        (live / "cards.json").write_text(json.dumps(dict(series="live", cards=cards)))

    def draw(self, user, days_ago, card_id):
        when = self.reset - timedelta(days=days_ago)
        (self.root / "clock").write_text(str(int(when.timestamp())))
        if card_id == "1":
            rolls = "10000 9999\n9750 0\n1 0\n"
        else:
            rolls = f"10000 0\n3 {int(card_id) - 2}\n"
        (self.root / "rolls").write_text(rolls)
        result = self.response(request("draw", user_id=user), "draw",
                               executable=BUILD / ("draw_test_engine" + SUFFIX))
        self.assertEqual(result["card"]["id"], card_id)

    def test_ac1_validation_before_dependencies(self):
        for user in (None, "", 123, "12x"):
            with self.subTest(user=user):
                self.response(request("profile", user_id=user, extra=True),
                              "profile", "INVALID_USER_ID", paths={})

    def test_ac2_unregistered_base_rate(self):
        user = "00018446744073709551616"
        self.check_profile(user, 0, 0, 0, 0, 200, False)
        self.config["rarity_rates_bp"].update(N=3950, UR=250)
        self.settings.write_text(json.dumps(self.config))
        self.check_profile(user, 0, 0, 0, 0, 250, False)
        self.config["ur_pity"]["start_after_misses"] = 0
        self.settings.write_text(json.dumps(self.config))
        self.check_profile(user, 0, 0, 0, 0, 250, False)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM users").fetchone(), (0,))

    def test_ac3_history_pity_and_game_day(self):
        self.prepare_draws()
        self.draw("123", 3, "2")
        self.draw("123", 2, "2")
        self.draw("123", 1, "3")
        self.draw("456", 0, "4")
        self.check_profile("123", 3, 2, 2, 0, 250, False)
        self.draw("123", 0, "1")
        self.check_profile("123", 4, 3, 2, 1, 450, True)
        # Recompute under current settings, including for a registered zero streak.
        self.config["ur_pity"].update(start_after_misses=0, max_rate_bp=600)
        self.settings.write_text(json.dumps(self.config))
        self.check_profile("123", 4, 3, 2, 1, 600, True)
        self.check_profile("456", 1, 1, 1, 0, 450, True)
        self.check_profile("789", 0, 0, 0, 0, 250, False)

    def test_ac4_independent_of_pool_cards_images_and_migrations(self):
        self.prepare_draws()
        self.draw("123", 0, "2")
        (self.data / "cards/live/2.png").unlink()
        self.check_profile("123", 1, 1, 1, 0, 250, True)
        for pool in ("{", '{"series":{}}', '{"series":{"live":{"active":false}}}'):
            with self.subTest(pool=pool):
                self.pool.write_text(pool)
                self.check_profile("123", 1, 1, 1, 0, 250, True)
        self.pool.unlink()
        (self.data / "cards").rename(self.root / "unavailable")
        self.check_profile("123", 1, 1, 1, 0, 250, True)

    def test_ac5_invalid_settings(self):
        self.prepare_draws()
        self.draw("123", 0, "1")
        before = self.snapshot()
        self.settings.unlink()
        self.response(request("profile"), "profile", "CONFIG_ERROR")
        self.config["rarity_rates_bp"]["N"] = 9750.0
        self.settings.write_text(json.dumps(self.config))
        for user in ("123", "456"):
            self.response(request("profile", user_id=user), "profile", "CONFIG_ERROR")
        self.assertEqual(self.snapshot(), before)

    def test_ac5_newer_schema(self):
        version, = self.conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
        future = self.sql / f"{version + 1:03}_future.sql"
        future.write_bytes(b"CREATE TABLE future(id INTEGER);\n")
        subprocess.run([PREPARE, "--next-version"], cwd=self.root, env=self.paths,
                       check=True, timeout=15)
        before = self.snapshot()
        self.response(request("profile"), "profile", "SCHEMA_TOO_NEW", paths=self.query_paths)
        self.assertEqual(self.snapshot(), before)

    def test_ac5_unreadable_version(self):
        broken = self.root / "broken.db"
        broken.write_bytes(b"not a SQLite database")
        self.response(request("profile"), "profile", "DB_ERROR",
                      paths={**self.query_paths, "DB_PATH": str(broken)})
