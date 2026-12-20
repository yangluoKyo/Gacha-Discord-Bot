"""TASK-0403. Exercise the database and schema checks in the real health action."""

import os
import sqlite3
import subprocess
import unittest
from contextlib import closing

from engine_case import EngineCase, PREPARE, request


class HealthDatabaseTest(EngineCase):
    def check_database(self, error, database, schema, version, **paths):
        result = self.response(request("health"), "health", error,
                               paths={**self.paths, **paths})
        self.assertEqual(result["checks"]["database"], database)
        self.assertEqual(result["checks"]["schema"], schema)
        self.assertEqual(result["schema_version"], version)

    def test_ac1_probe_preserves_rows_migrations_and_mode(self):
        with closing(sqlite3.connect(self.db, timeout=0, isolation_level=None)) as peer:
            peer.execute("INSERT INTO users(user_id, created_at, updated_at) "
                         "VALUES ('123', '2026-08-15T10:00:00Z', '2026-08-15T10:00:00Z')")
            before = list(peer.iterdump())
            # A separate path error keeps this test independent of game content.
            self.check_database("MIGRATION_ERROR", "ok", "ok", 1,
                                MIGRATION_DIR=str(self.root / "missing"))
            peer.execute("BEGIN IMMEDIATE")
            peer.execute("ROLLBACK")
            self.assertEqual(list(peer.iterdump()), before)
            self.assertEqual(peer.execute("PRAGMA journal_mode").fetchone(), ("wal",))

    def test_ac1_non_wal_fails_without_repair(self):
        with closing(sqlite3.connect(self.db)) as conn:
            self.assertEqual(conn.execute("PRAGMA journal_mode=DELETE").fetchone(), ("delete",))
        self.check_database("DB_ERROR", "DB_ERROR", "ok", 1)
        with closing(sqlite3.connect(self.db)) as conn:
            self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone(), ("delete",))

    @unittest.skipUnless(os.name == "posix" and os.geteuid() != 0, "needs unprivileged POSIX")
    def test_ac1_read_only_keeps_version(self):
        mode = self.db.stat().st_mode
        try:
            self.db.chmod(0o444)
            self.check_database("DB_ERROR", "DB_ERROR", "ok", 1)
        finally:
            self.db.chmod(mode)

    def test_ac1_writer_holds_lock_past_timeout(self):
        with closing(sqlite3.connect(self.db)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            self.check_database("DB_ERROR", "DB_ERROR", "ok", 1)
            self.assertTrue(writer.in_transaction)

    def test_ac2_not_a_database_has_no_version(self):
        broken = self.root / "broken.db"
        broken.write_bytes(b"not a SQLite database")
        self.check_database("DB_ERROR", "DB_ERROR", "skipped", None, DB_PATH=str(broken))
        self.assertEqual(broken.read_bytes(), b"not a SQLite database")

    def test_ac2_target_is_compiled_not_highest_filename(self):
        (self.sql / "002_future.sql").write_bytes(b"CREATE TABLE future(id INTEGER);\n")
        (self.data / "config/settings.json").unlink()
        self.check_database("CONFIG_ERROR", "ok", "ok", 1)
        subprocess.run([PREPARE, "--next-version"], cwd=self.root, env=self.paths,
                       check=True, timeout=15)
        self.check_database("SCHEMA_TOO_NEW", "ok", "SCHEMA_TOO_NEW", 2)
