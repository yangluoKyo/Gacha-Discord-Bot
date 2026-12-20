"""TASK-0308. Replay a committed result through the production draw entry."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

from engine_case import EngineCase, request


class DailyResultTest(EngineCase):
    def setUp(self):
        super().setUp()
        del self.paths["MIGRATION_DIR"]
        self.settings = self.data / "config/settings.json"
        self.pool = self.data / "config/pool.json"
        self.series = self.data / "cards/retired"
        self.series.mkdir()
        self.card = {
            "id": "18446744073709551616", "name": "moon", "display_name": "月",
            "rarity": "SSR", "image_path": "[SSR]moon.png", "weight": 3,
        }
        self.write_manifest()

        # Keep the real process far from a reset. Exact boundaries use GameClock in C++.
        now = datetime.now(timezone.utc)
        reset = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=12)
        settings = json.loads(self.settings.read_text())
        if reset.hour == settings["daily_reset_utc_hour"]:
            reset -= timedelta(hours=1)
        settings["daily_reset_utc_hour"] = reset.hour
        self.settings.write_text(json.dumps(settings))
        self.next_draw = (reset + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        day = reset.date().isoformat()
        stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        self.conn = self.enterContext(closing(sqlite3.connect(self.db, isolation_level=None)))
        self.conn.execute("INSERT INTO users VALUES ('123', 1, 1, ?, ?, ?)", (day, stamp, stamp))
        self.conn.execute("INSERT INTO inventory VALUES ('123', ?, ?)", (self.card["id"], stamp))
        self.conn.execute(
            "INSERT INTO draw_history (user_id, card_id, card_name, series, rarity, draw_day, "
            "drawn_at, ur_rate_bp, non_ur_streak_before, is_new) "
            "VALUES ('123', ?, 'moon', 'retired', 'SSR', ?, ?, 200, 0, 1)",
            (self.card["id"], day, stamp),
        )

    def write_manifest(self):
        manifest = {"series": "retired", "cards": [self.card]}
        (self.series / "cards.json").write_text(json.dumps(manifest))

    def snapshot(self):
        return [self.conn.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
                for table in ("users", "inventory", "draw_history")]

    def check_draw(self, code, user_id="123"):
        before = self.snapshot()
        result = self.response(request("draw", user_id=user_id), "draw", code)
        self.assertEqual(self.snapshot(), before)
        if code != "ALREADY_DREW_TODAY":
            self.assertNotIn("today_card", result)
            self.assertNotIn("next_draw_at", result)
            return
        expected = dict(self.card, series="retired", image_path=str(self.series / "[SSR]moon.png"))
        del expected["weight"]
        self.assertEqual(result["today_card"], expected)
        self.assertEqual(result["next_draw_at"], self.next_draw)
        self.assertNotIn("stats", result)
        self.assertNotIn("draw", result)

    def test_ac1_ac3_ac4_replay_without_pool_images_or_migrations(self):
        self.check_draw("ALREADY_DREW_TODAY")
        for pool in ("{", '{"series":{"gone":{"active":true}}}', '{"series":{}}',
                     '{"series":{"retired":{"active":false}}}',
                     '{"series":{"retired":{"active":true}}}'):
            with self.subTest(pool=pool):
                self.pool.write_text(pool)
                self.check_draw("ALREADY_DREW_TODAY")

    def test_ac4_optional_display_name(self):
        del self.card["display_name"]
        self.write_manifest()
        self.check_draw("ALREADY_DREW_TODAY")

    def test_ac1_schema_and_settings_before_eligibility(self):
        self.settings.write_text("{}")
        self.check_draw("CONFIG_ERROR")
        self.conn.execute("UPDATE schema_migrations SET version = 2")
        self.check_draw("SCHEMA_TOO_NEW")
        self.conn.execute("DELETE FROM schema_migrations")
        self.check_draw("SCHEMA_OUTDATED")

    def test_ac5_unknown_id(self):
        self.card["id"] = "99"  # A matching name cannot replace the recorded ID.
        self.write_manifest()
        self.check_draw("CARD_NOT_FOUND")

    def test_ac5_invalid_unrelated_series(self):
        (self.data / "cards/other").mkdir()
        (self.data / "cards/other/cards.json").write_text("{")
        self.check_draw("CONFIG_ERROR")

    def test_ac5_missing_history(self):
        self.conn.execute("DELETE FROM draw_history")
        self.check_draw("DB_ERROR")

    def test_ac5_failed_creation_rolls_back(self):
        self.conn.execute("CREATE TRIGGER reject AFTER INSERT ON users "
                          "BEGIN SELECT RAISE(FAIL, 'fixture'); END")
        self.check_draw("DB_ERROR", user_id="456")
