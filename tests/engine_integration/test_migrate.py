"""TASK-0406. Run the migrate protocol against private copies of the SQL files."""

import hashlib
import sqlite3
from contextlib import closing

from engine_case import ENGINE, MIGRATE_V3, EngineCase, request


class MigrateTest(EngineCase):
    prepare_database = False

    def setUp(self):
        super().setUp()
        self.initial = self.sql / "001_initial.sql"
        # The filenames sort in reverse version order.
        self.second = self.sql / "2_change.sql"
        self.third = self.sql / "003_finish.sql"

    def migrate(self, count=None, *, engine=ENGINE, error=None):
        result = self.response(request("migrate"), "migrate", error, executable=engine)
        if error is None:
            self.assertEqual(result["schema_version"], 1 if engine == ENGINE else 3)
            self.assertEqual(result["applied_count"], count)
        else:
            self.assertNotIn(str(self.root), result["message"])

    def rows(self, sql):
        with closing(sqlite3.connect(self.db.as_uri() + "?mode=ro", uri=True)) as conn:
            return conn.execute(sql).fetchall()

    def history(self):
        return self.rows("SELECT version, applied_at, checksum FROM schema_migrations "
                         "ORDER BY version")

    def snapshot(self):
        with closing(sqlite3.connect(self.db.as_uri() + "?mode=ro", uri=True)) as conn:
            return list(conn.iterdump())

    def test_ac1_ac2_create_without_content_and_repeat(self):
        del self.paths["DATA_DIR"]
        self.data.rename(self.root / "unused")
        self.assertFalse(self.db.exists())
        self.migrate(1)
        self.assertEqual(self.rows("PRAGMA journal_mode"), [("wal",)])
        objects = dict(self.rows("SELECT name, type FROM sqlite_master"))
        for table in ("users", "inventory", "draw_history", "schema_migrations"):
            self.assertEqual(objects[table], "table")
        for index in ("idx_draw_history_user_time", "idx_draw_history_user_day"):
            self.assertEqual(objects[index], "index")
        before = self.snapshot()
        self.paths["DATA_DIR"] = "invalid"
        self.migrate(0)
        self.assertEqual(self.snapshot(), before)

    def test_ac1_database_open_and_read_errors(self):
        self.response(request("migrate"), "migrate", "DB_ERROR",
                      paths={**self.paths, "DB_PATH": str(self.root / "missing" / "db")})
        self.db.write_bytes(b"not a SQLite database")
        self.migrate(error="DB_ERROR")
        self.assertEqual(self.db.read_bytes(), b"not a SQLite database")

    def test_ac1_write_lock_during_upgrade(self):
        self.migrate(1)
        before = self.snapshot()
        self.second.write_bytes(b"CREATE TABLE change(id INTEGER);\n")
        self.third.write_bytes(b"CREATE TABLE finish(id INTEGER);\n")
        with closing(sqlite3.connect(self.db)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            self.migrate(engine=MIGRATE_V3, error="DB_ERROR")
            self.assertTrue(writer.in_transaction)
        self.assertEqual(self.snapshot(), before)

    def test_ac2_ac3_upgrade_checksums_and_newer_database(self):
        self.db.touch()
        self.second.write_bytes(b"CREATE TABLE change(id INTEGER);\n")
        self.third.write_bytes(b"INSERT INTO change VALUES (42);  \n")
        self.migrate(1)
        self.assertEqual(len(self.history()), 1)
        self.migrate(2, engine=MIGRATE_V3)
        self.assertEqual(self.rows("SELECT * FROM change"), [(42,)])
        files = (self.initial, self.second, self.third)
        history = self.history()
        self.assertEqual([v for v, _, _ in history], [1, 2, 3])
        for (_, stamp, checksum), path in zip(history, files):
            self.assertRegex(stamp, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
            self.assertEqual(checksum, hashlib.sha256(path.read_bytes()).hexdigest())
        before = self.snapshot()
        self.migrate(0, engine=MIGRATE_V3)
        self.migrate(error="SCHEMA_TOO_NEW")
        self.assertEqual(self.snapshot(), before)
        self.third.unlink()  # Too new takes precedence over missing history files.
        self.migrate(error="SCHEMA_TOO_NEW")
        self.assertEqual(self.snapshot(), before)

    def test_ac3_missing_or_modified_history_blocks_rerun_and_upgrade(self):
        self.migrate(1)
        before = self.snapshot()
        self.second.write_bytes(b"CREATE TABLE change(id INTEGER);\n")
        self.third.write_bytes(b"CREATE TABLE finish(id INTEGER);\n")
        original = self.initial.read_bytes()
        self.initial.unlink()
        for content in (None, original + b" "):
            with self.subTest(missing=content is None):
                if content is not None:
                    self.initial.write_bytes(content)
                for engine in (ENGINE, MIGRATE_V3):
                    self.migrate(engine=engine, error="MIGRATION_ERROR")
                    self.assertEqual(self.snapshot(), before)

    def test_ac3_preflight_checks_all_pending_bytes_before_execution(self):
        self.migrate(1)
        before = self.snapshot()
        self.second.write_bytes(b"CREATE TABLE change(id INTEGER);\n")
        for sql in (b"\xef\xbb\xbfSELECT 1;\n", b"SELECT 1;\r\n", b"-- a\rb\nSELECT 1;"):
            with self.subTest(sql=sql):
                self.third.write_bytes(sql)
                self.migrate(engine=MIGRATE_V3, error="MIGRATION_ERROR")
                self.assertEqual(self.snapshot(), before)

    def test_ac4_first_version_failure_rolls_back(self):
        self.initial.write_bytes(self.initial.read_bytes() + b"INSERT INTO missing VALUES (1);\n")
        self.migrate(error="MIGRATION_ERROR")
        self.assertEqual(self.history(), [])
        self.assertEqual(self.rows("SELECT name FROM sqlite_master WHERE type='table'"),
                         [("schema_migrations",)])

    def test_ac4_commit_failure_preserves_first_version_and_stops_then_retries(self):
        # Deferred references fail at COMMIT, after the version row has been inserted.
        self.second.write_bytes(
            b"CREATE TABLE pending(id TEXT REFERENCES users(user_id) "
            b"DEFERRABLE INITIALLY DEFERRED);\nINSERT INTO pending VALUES ('123');\n"
        )
        self.third.write_bytes(b"CREATE TABLE finish(id INTEGER);\n")
        self.migrate(engine=MIGRATE_V3, error="MIGRATION_ERROR")
        first = self.history()
        self.assertEqual([v for v, _, _ in first], [1])
        self.assertEqual(self.rows("SELECT * FROM users"), [])
        self.assertEqual(self.rows("SELECT name FROM sqlite_master "
                                   "WHERE name IN ('pending', 'finish')"), [])
        self.second.write_bytes(b"CREATE TABLE pending(id TEXT);\n")
        self.migrate(2, engine=MIGRATE_V3)
        self.assertEqual(self.history()[:1], first)
        self.assertEqual([v for v, _, _ in self.history()], [1, 2, 3])

    def test_ac5_rebuild_preserves_children_and_restores_foreign_keys(self):
        self.migrate(1)
        with closing(sqlite3.connect(self.db)) as conn:
            conn.executescript("""
                INSERT INTO users(user_id, created_at, updated_at)
                    VALUES ('123', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z');
                INSERT INTO inventory VALUES ('123', '7', '2026-01-01T00:00:00Z');
                INSERT INTO draw_history(user_id, card_id, card_name, series, rarity,
                    draw_day, drawn_at, ur_rate_bp, non_ur_streak_before, is_new)
                    VALUES ('123','7','card','live','N','2026-01-01','2026-01-01T00:00:00Z',200,0,1);
            """)
        before = self.snapshot()
        marker = b"-- inudoge:rebuild-tables\n"
        rebuild = (
            b"CREATE TABLE replacement(user_id TEXT PRIMARY KEY, total_draws INTEGER, "
            b"non_ur_streak INTEGER, last_draw_day TEXT, created_at TEXT, updated_at TEXT);\n"
            b"INSERT INTO replacement SELECT * FROM users;\n"
            b"DROP TABLE users;\nALTER TABLE replacement RENAME TO users;\n"
        )
        # The following ordinary migration must see foreign keys enabled again.
        self.third.write_bytes(b"CREATE TABLE checked(enabled INTEGER CHECK(enabled=1));\n"
                               b"INSERT INTO checked SELECT * FROM pragma_foreign_keys;\n")
        for sql in (rebuild, b" " + marker + rebuild, marker + rebuild + b"DELETE FROM users;\n"):
            with self.subTest(sql=sql):
                self.second.write_bytes(sql)
                self.migrate(engine=MIGRATE_V3, error="MIGRATION_ERROR")
                self.assertEqual(self.snapshot(), before)
        self.second.write_bytes(marker + rebuild)
        self.migrate(2, engine=MIGRATE_V3)
        self.assertEqual(self.rows("SELECT * FROM checked"), [(1,)])
        self.assertEqual(self.rows("PRAGMA foreign_key_check"), [])
        for table in ("inventory", "draw_history"):
            self.assertEqual(self.rows(f"SELECT user_id, card_id FROM {table}"), [("123", "7")])
