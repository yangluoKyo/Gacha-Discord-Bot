"""Shared subprocess harness. Only the three test paths reach engine processes."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BUILD = Path(os.environ.get("INUDOGE_TEST_BUILD", REPO / "engine/build")).resolve()
SUFFIX = ".exe" if os.name == "nt" else ""
if (BUILD / "Release" / ("inudoge-engine" + SUFFIX)).is_file():
    BUILD = BUILD / "Release"
ENGINE = BUILD / ("inudoge-engine" + SUFFIX)
MIGRATE_V3 = BUILD / ("migrate_test_engine" + SUFFIX)
PLAYERS = ("draw", "profile", "inventory")


def request(action, **fields):
    args = {"protocol_version": 1, "action": action}
    if action in PLAYERS:
        args["user_id"] = "123"
    return {**args, **fields}


class EngineCase(unittest.TestCase):
    prepare_database = True

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.db = self.root / "test.db"
        self.data = self.root / "data"
        self.sql = self.root / "sql"
        (self.data / "config").mkdir(parents=True)
        (self.data / "cards").mkdir()
        shutil.copy(REPO / "config/settings.json", self.data / "config")
        shutil.copytree(REPO / "engine/sql", self.sql)
        self.paths = {
            "DB_PATH": str(self.db),
            "DATA_DIR": str(self.data),
            "MIGRATION_DIR": str(self.sql),
        }
        if self.prepare_database:
            self.response(request("migrate"), "migrate")
            self.assertTrue(self.db.is_file())

    def upgrade_to_v3(self):
        (self.sql / "002_future.sql").write_bytes(b"CREATE TABLE future_v2(id INTEGER);\n")
        (self.sql / "003_future.sql").write_bytes(b"CREATE TABLE future_v3(id INTEGER);\n")
        result = self.response(request("migrate"), "migrate", executable=MIGRATE_V3)
        self.assertEqual(result["schema_version"], 3)
        self.assertEqual(result["applied_count"], 2)

    def invoke(self, payload, *, paths=None, stdout=subprocess.PIPE, executable=ENGINE):
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        return subprocess.run(
            [executable], cwd=self.root, env=self.paths if paths is None else paths,
            input=raw, stdout=stdout, stderr=subprocess.PIPE, timeout=15, check=False,
        )

    def response(self, payload, action, error=None, **kwargs):
        return self.check_response(self.invoke(payload, **kwargs), action, error)

    def check_response(self, process, action, error):
        self.assertEqual(process.returncode, 0, process.stderr)
        result = json.loads(process.stdout.decode("utf-8"))
        self.assertIsInstance(result, dict)
        self.assertIs(type(result["protocol_version"]), int)
        self.assertEqual(result["protocol_version"], 1)
        self.assertEqual(result["action"], action)
        self.assertIs(result["ok"], error is None)
        if error is not None:
            self.assertEqual(result["error_code"], error)
            self.assertIsInstance(result["message"], str)
            self.assertTrue(result["message"])
        if action in PLAYERS and error is None:
            self.assertIsInstance(result["user_id"], str)
            self.check_player_result(action, result)
        if error == "ALREADY_DREW_TODAY":
            self.check_card(result["today_card"])
            self.assertRegex(result["next_draw_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        if action == "migrate" and error is None:
            self.assertIs(type(result["schema_version"]), int)
            self.assertIs(type(result["applied_count"]), int)
        if action == "health" and error not in ("INVALID_ARGUMENT", "UNSUPPORTED_PROTOCOL_VERSION"):
            self.assertIsInstance(result["checks"], dict)
            self.assertEqual(set(result["checks"]), {
                "database", "schema", "migration_dir", "settings",
                "pool", "cards", "card_refs", "active_pool",
            })
            for status in result["checks"].values():
                self.assertIsInstance(status, str)
            self.assertIn(type(result["schema_version"]), (int, type(None)))
        return result

    def check_card(self, card):
        for key in ("id", "name", "series", "rarity", "image_path"):
            self.assertIsInstance(card[key], str)
        self.assertTrue(Path(card["image_path"]).is_absolute())
        if "display_name" in card:
            self.assertIsInstance(card["display_name"], str)

    def check_player_result(self, action, result):
        if action == "inventory":
            for key in ("page", "page_size", "total_items", "total_pages"):
                self.assertIs(type(result[key]), int)
            self.assertIsInstance(result["cards"], list)
            for card in result["cards"]:
                self.check_card(card)
                self.assertIsInstance(card["first_obtained_at"], str)
            return

        stats = result["stats"]
        for key in ("total_draws", "non_ur_streak"):
            self.assertIs(type(stats[key]), int)
        if action == "profile":
            for key in ("unique_cards", "unique_ur_cards"):
                self.assertIs(type(stats[key]), int)
            self.assertIs(type(stats["drew_today"]), bool)
            rates = (stats["current_ur_rate_bp"],)
        else:
            self.check_card(result["card"])
            draw = result["draw"]
            self.assertIs(type(draw["is_new"]), bool)
            rates = (draw["ur_rate_bp"], draw["next_ur_rate_bp"])
        for rate in rates:
            self.assertIs(type(rate), int)
            self.assertTrue(0 <= rate <= 10000)
