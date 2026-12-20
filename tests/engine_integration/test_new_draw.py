"""TASK-0309. Exercise the production draw action with deterministic content."""

import json
import sqlite3
from contextlib import closing

from engine_case import EngineCase, request


class NewDrawTest(EngineCase):
    def setUp(self):
        super().setUp()
        del self.paths["MIGRATION_DIR"]
        self.conn = self.enterContext(closing(sqlite3.connect(self.db, isolation_level=None)))
        config = self.data / "config"
        settings = json.loads((config / "settings.json").read_text())
        # First roll must be N, but a later draw can reach UR.
        settings["rarity_rates_bp"] = dict(N=10000, R=0, SR=0, SSR=0, UR=0)
        settings["ur_pity"]["start_after_misses"] = 1
        (config / "settings.json").write_text(json.dumps(settings))
        self.pool = config / "pool.json"
        self.pool.write_text(json.dumps({"series": {
            "live": {"active": True}, "retired": {"active": False},
        }}))
        self.live = self.data / "cards/live"
        self.retired = self.data / "cards/retired"
        self.live.mkdir()
        self.retired.mkdir()
        self.normal = dict(id="1", name="sun", display_name="日", rarity="N",
                           weight=1, image_path="sun.png")
        ultra = dict(id="2", name="moon", rarity="UR", weight=1, image_path="moon.png")
        self.manifest(self.live, [self.normal, ultra])
        self.manifest(self.retired, [dict(self.normal, id="3")])  # No retired image.
        for card in (self.normal, ultra):
            (self.live / card["image_path"]).write_bytes(b"image")

    def manifest(self, directory, cards):
        (directory / "cards.json").write_text(json.dumps({
            "series": directory.name, "cards": cards,
        }))

    def snapshot(self):
        return [self.conn.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
                for table in ("users", "inventory", "draw_history")]

    def rejected(self, code):
        before = self.snapshot()
        result = self.response(request("draw"), "draw", code)
        self.assertEqual(self.snapshot(), before)
        self.assertTrue({"card", "draw", "stats"}.isdisjoint(result))

    def test_ac1_ac3_commit_and_replay(self):
        result = self.response(request("draw"), "draw")
        self.assertEqual(result["user_id"], "123")
        self.assertEqual(result["card"], dict(id="1", name="sun", display_name="日",
                                             series="live", rarity="N",
                                             image_path=str(self.live / "sun.png")))
        self.assertIs(result["draw"]["is_new"], True)
        self.assertEqual(result["draw"], dict(is_new=True, ur_rate_bp=0, next_ur_rate_bp=200))
        self.assertEqual(result["stats"], dict(total_draws=1, non_ur_streak=1))
        for value in (result["draw"]["ur_rate_bp"], result["draw"]["next_ur_rate_bp"],
                      *result["stats"].values()):
            self.assertIs(type(value), int)

        users, inventory, history = self.snapshot()
        day, stamp = users[0][3:5]
        self.assertEqual(users, [("123", 1, 1, day, stamp, stamp)])
        self.assertEqual(inventory, [("123", "1", stamp)])
        self.assertEqual([row[1:] for row in history], [
            ("123", "1", "sun", "live", "N", day, stamp, 0, 0, 1),
        ])
        self.pool.unlink()
        replay = self.response(request("draw"), "draw", "ALREADY_DREW_TODAY")
        self.assertEqual(replay["today_card"], result["card"])
        self.assertEqual(self.snapshot(), [users, inventory, history])

    def test_ac4_duplicate_ur_preserves_first_obtained_time(self):
        stamp = "2020-01-01T10:00:00Z"
        self.conn.execute("INSERT INTO users VALUES ('123', 51, 50, '2020-02-20', ?, ?)",
                          (stamp, "2020-02-20T10:00:00Z"))
        self.conn.execute("INSERT INTO inventory VALUES ('123', '2', ?)", (stamp,))
        result = self.response(request("draw"), "draw")
        self.assertEqual(result["card"]["id"], "2")
        self.assertNotIn("display_name", result["card"])
        self.assertIs(result["draw"]["is_new"], False)
        self.assertEqual(result["draw"], dict(is_new=False, ur_rate_bp=10000, next_ur_rate_bp=0))
        self.assertEqual(result["stats"], dict(total_draws=52, non_ur_streak=0))
        users, inventory, history = self.snapshot()
        self.assertEqual(inventory, [("123", "2", stamp)])
        self.assertEqual(len(history), 1)
        day, drawn_at = history[0][6:8]
        self.assertNotEqual(day, "2020-02-20")
        self.assertEqual(users, [("123", 52, 0, day, stamp, drawn_at)])
        self.assertEqual(history[0][1:], ("123", "2", "moon", "live", "UR",
                                         day, drawn_at, 10000, 50, 0))

    def test_ac1_ac5_pool_errors_undo_player_creation(self):
        self.pool.unlink()
        self.rejected("POOL_INVALID")
        self.pool.write_text('{"series":{"missing":{"active":false}}}')
        self.rejected("POOL_INVALID")
        self.pool.write_text('{"series":{}}')
        self.rejected("POOL_EMPTY")
        self.pool.write_text('{"series":{"live":{"active":true}}}')
        self.manifest(self.live, [self.normal])
        self.rejected("POOL_INVALID")  # No UR despite future pity.

    def test_ac1_ac5_all_metadata_and_only_enabled_images(self):
        (self.retired / "cards.json").write_text("{")
        self.rejected("CONFIG_ERROR")
        self.manifest(self.retired, [])
        (self.live / "moon.png").unlink()
        self.rejected("CONFIG_ERROR")  # UR cannot be selected on this draw.

    def test_ac5_history_failure_restores_existing_player(self):
        stamp = "2020-01-01T10:00:00Z"
        self.conn.execute("INSERT INTO users VALUES ('123', 1, 0, '2020-01-01', ?, ?)",
                          (stamp, stamp))
        self.conn.execute("CREATE TRIGGER reject BEFORE INSERT ON draw_history "
                          "BEGIN SELECT RAISE(FAIL, 'fixture'); END")
        self.rejected("DB_ERROR")

    def test_ac5_commit_failure_undoes_all_three_writes(self):
        self.conn.executescript("""
            CREATE TABLE deferred_check (
                user_id TEXT REFERENCES users(user_id) DEFERRABLE INITIALLY DEFERRED
            );
            CREATE TRIGGER reject AFTER INSERT ON draw_history BEGIN
                INSERT INTO deferred_check VALUES ('missing');
            END;
        """)
        self.rejected("DB_ERROR")
