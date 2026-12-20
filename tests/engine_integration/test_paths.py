"""TASK-0302 AC3–AC4. Real file types, isolated databases and action dependencies."""

import os
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from engine_case import PLAYERS, EngineCase, request


class PathsTest(EngineCase):
    def test_required_paths(self):
        for action in (*PLAYERS, "health", "migrate"):
            required = ["DB_PATH"]
            if action != "migrate":
                required.append("DATA_DIR")
            if action not in PLAYERS:
                required.append("MIGRATION_DIR")
            for name in required:
                wrong_type = self.data if name == "DB_PATH" else self.db
                relative = Path(self.paths[name]).name  # Valid if resolved against cwd.
                for value in (None, "", relative, str(wrong_type), str(self.db / "child")):
                    with self.subTest(action=action, name=name, value=value):
                        paths = self.paths.copy()
                        if value is None:
                            del paths[name]
                        else:
                            paths[name] = value
                        self.response(request(action), action, "CONFIG_ERROR", paths=paths)

    def test_missing_directories(self):
        missing = str(self.root / "absent")
        for action in (*PLAYERS, "health"):
            self.response(request(action), action, "CONFIG_ERROR",
                          paths={**self.paths, "DATA_DIR": missing})
        for action in ("migrate", "health"):
            self.response(request(action), action, "MIGRATION_ERROR",
                          paths={**self.paths, "MIGRATION_DIR": missing})

    @unittest.skipUnless(os.name == "posix" and os.geteuid() != 0, "needs unprivileged POSIX")
    def test_unreadable_directories(self):
        for path, action, code in ((self.sql, "migrate", "MIGRATION_ERROR"),
                                   (self.data, "draw", "CONFIG_ERROR")):
            mode = path.stat().st_mode
            try:
                path.chmod(0)
                self.response(request(action), action, code)
            finally:
                path.chmod(mode)

    def test_environment_isolation(self):
        for action in (*PLAYERS, "health", "migrate"):
            with self.subTest(action=action), patch("subprocess.run", wraps=subprocess.run) as run:
                self.response(request(action, extra=True), action, "INVALID_ARGUMENT")
                env = run.call_args.kwargs["env"]
                self.assertEqual(env, {"DATA_DIR": str(self.data), "DB_PATH": str(self.db),
                                       "MIGRATION_DIR": str(self.sql)})
                for value in env.values():
                    self.assertTrue(Path(value).resolve().is_relative_to(self.root))

    def test_migrated_database_and_independent_health_checks(self):
        result = self.response(request("health"), "health", "MIGRATION_ERROR",
                               paths={**self.paths, "MIGRATION_DIR": str(self.root / "gone")})
        self.assertEqual(result["schema_version"], 1)
        self.assertEqual(result["checks"]["database"], "ok")
        self.assertEqual(result["checks"]["schema"], "ok")
        self.assertEqual(result["checks"]["migration_dir"], "MIGRATION_ERROR")
        self.assertEqual(result["checks"]["settings"], "ok")

    def test_multiple_invalid_paths(self):
        result = self.response(request("health"), "health", "CONFIG_ERROR",
                               paths={"MIGRATION_DIR": str(self.root / "absent")})
        self.assertIsNone(result["schema_version"])
        self.assertEqual(result["checks"], {
            "database": "CONFIG_ERROR", "schema": "skipped",
            "migration_dir": "MIGRATION_ERROR", "settings": "CONFIG_ERROR",
            "pool": "skipped", "cards": "skipped", "card_refs": "skipped",
            "active_pool": "skipped",
        })


class MissingDatabaseTest(EngineCase):
    prepare_database = False

    def test_existing_only(self):
        for action in (*PLAYERS, "health"):
            with self.subTest(action=action):
                result = self.response(request(action), action, "DB_ERROR")
                self.assertFalse(self.db.exists())
                if action == "health":
                    self.assertIsNone(result["schema_version"])
                    self.assertEqual(result["checks"]["database"], "DB_ERROR")
                    self.assertEqual(result["checks"]["settings"], "ok")

    def test_irrelevant_migrations_and_normalization(self):
        paths = self.paths.copy()
        del paths["MIGRATION_DIR"]
        for action in PLAYERS:
            fields = {"rarity": "sr"} if action == "inventory" else {}
            self.response(request(action, **fields), action, "DB_ERROR", paths=paths)
            self.assertFalse(self.db.exists())

    def test_empty_database_is_not_upgraded(self):
        self.db.touch()
        for action in PLAYERS:
            self.response(request(action), action, "SCHEMA_OUTDATED")
        result = self.response(request("health"), "health", "SCHEMA_OUTDATED")
        self.assertEqual(result["schema_version"], 0)

    def test_migration_directory_before_creation(self):
        paths = {"DB_PATH": str(self.db), "MIGRATION_DIR": str(self.root / "gone")}
        self.response(request("migrate"), "migrate", "MIGRATION_ERROR", paths=paths)
        self.assertFalse(self.db.exists())
