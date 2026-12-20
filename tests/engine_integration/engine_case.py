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
            input=raw, stdout=stdout, stderr=subprocess.PIPE, timeout=15,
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
        if action == "migrate" and error is None:
            self.assertIs(type(result["schema_version"]), int)
            self.assertIs(type(result["applied_count"]), int)
        if action == "health" and error not in ("INVALID_ARGUMENT", "UNSUPPORTED_PROTOCOL_VERSION"):
            self.assertEqual(set(result["checks"]), {
                "database", "schema", "migration_dir", "settings",
                "pool", "cards", "card_refs", "active_pool",
            })
            for status in result["checks"].values():
                self.assertIsInstance(status, str)
            self.assertIn(type(result["schema_version"]), (int, type(None)))
        return result
