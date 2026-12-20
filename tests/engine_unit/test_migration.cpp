// TASK-0204: schema_migrations, migration.cpp orchestration and table rebuilds.
// TASK-0205: initial schema, using a copy of the repository migration.
// TASK-0206: transaction and migration checks on populated initial databases.
// Each test uses its own temporary DB_PATH and MIGRATION_DIR and inspects the
// database through db.h. This file also checks that migration.h does not expose SQLite.

#include <doctest/doctest.h>

#include <atomic>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iterator>
#include <optional>
#include <random>
#include <regex>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

#include "build_info.h"
#include "db.h"
#include "migration.h"
#include "sha256.h"

#if defined(SQLITE_VERSION) || defined(SQLITE_OK)
#error "migration.h must not expose <sqlite3.h> to its users"
#endif

namespace fs = std::filesystem;
using inudoge::db::Database;
using inudoge::db::DbError;
using inudoge::db::EXPECTED_SCHEMA_VERSION;
using inudoge::db::OpenMode;
using inudoge::db::WriteTransaction;
using inudoge::migration::MigrationError;
using inudoge::migration::MigrationFile;
using inudoge::migration::Options;
using inudoge::migration::Result;
namespace migration = inudoge::migration;

namespace {

// Same bytes as `printf '...' | sha256sum` gave
// a82d0e4ba2e15896668dab38b6abe4060cabde6b5b34f26661e19c96d3888049.
const std::string kV1 =
    "CREATE TABLE parent (id INTEGER PRIMARY KEY, name TEXT NOT NULL);\n"
    "INSERT INTO parent VALUES (1, 'a'), (2, 'b');\n";
const std::string kV1Sha256 = "a82d0e4ba2e15896668dab38b6abe4060cabde6b5b34f26661e19c96d3888049";
const std::string kV2 =
    "CREATE TABLE child (id INTEGER PRIMARY KEY,"
    " parent_id INTEGER NOT NULL REFERENCES parent(id));\n"
    "INSERT INTO child VALUES (10, 1), (11, 2);\n";
const std::string kV3 = "CREATE INDEX child_parent ON child(parent_id);\n";
// S§4.4 step 3: create the new table, copy, drop the old one, rename, restore indexes.
const std::string kRebuildParent =
    "CREATE TABLE parent_new (id INTEGER PRIMARY KEY, name TEXT NOT NULL, note TEXT);\n"
    "INSERT INTO parent_new (id, name) SELECT id, name FROM parent;\n"
    "DROP TABLE parent;\n"
    "ALTER TABLE parent_new RENAME TO parent;\n"
    "CREATE INDEX parent_name ON parent(name);\n";
// Same shape, but drops parent 2 while child 11 still points at it.
const std::string kRebuildParentLosingRows =
    "CREATE TABLE parent_new (id INTEGER PRIMARY KEY, name TEXT NOT NULL, note TEXT);\n"
    "INSERT INTO parent_new (id, name) SELECT id, name FROM parent WHERE id = 1;\n"
    "DROP TABLE parent;\n"
    "ALTER TABLE parent_new RENAME TO parent;\n";

const std::string kFixedTime = "2026-08-16T02:15:31Z";

class TempDir {
public:
    TempDir() {
        static std::atomic<int> counter{0};
        std::random_device rd;
        path_ = fs::temp_directory_path() /
                ("inudoge_migration_test_" + std::to_string(rd()) + "_" +
                 std::to_string(counter++));
        fs::create_directories(path_ / "sql");
    }
    ~TempDir() {
        std::error_code ec;
        fs::remove_all(path_, ec);
    }
    fs::path db() const { return path_ / "inudoge.db"; }
    fs::path sql() const { return path_ / "sql"; }

    void write(const std::string& name, const std::string& bytes) const {
        std::ofstream out(sql() / name, std::ios::binary | std::ios::trunc);
        REQUIRE(out);
        out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    }

private:
    fs::path path_;
};

Options fixed_clock() {
    Options options;
    options.applied_at = [] { return kFixedTime; };
    return options;
}

// S§4.2: the first line that marks a table-rebuild migration.
std::string marked(const std::string& sql) {
    return std::string(migration::kRebuildMarker) + "\n" + sql;
}

std::int64_t scalar(Database& db, const std::string& sql) {
    auto stmt = db.prepare(sql);
    REQUIRE(stmt.step());
    return stmt.column_int64(0);
}

bool table_exists(Database& db, const std::string& name) {
    auto stmt = db.prepare("SELECT count(*) FROM sqlite_master WHERE name = ?1;");
    stmt.bind(1, name);
    REQUIRE(stmt.step());
    return stmt.column_int64(0) == 1;
}

struct Row {
    std::int64_t version;
    std::string applied_at;
    std::string checksum;
    bool operator==(const Row&) const = default;
};

std::vector<Row> history(const fs::path& path) {
    auto db = Database::open(path, OpenMode::ExistingCheckOnly);
    auto stmt =
        db.prepare("SELECT version, applied_at, checksum FROM schema_migrations ORDER BY version;");
    std::vector<Row> rows;
    while (stmt.step()) {
        rows.push_back({stmt.column_int64(0), stmt.column_text(1), stmt.column_text(2)});
    }
    return rows;
}

std::optional<MigrationError::Kind> migration_error(const std::function<void()>& action) {
    try {
        action();
    } catch (const MigrationError& error) {
        return error.kind();
    }
    return std::nullopt;
}

constexpr auto kMigration = MigrationError::Kind::Migration;
constexpr auto kTooNew = MigrationError::Kind::SchemaTooNew;

std::string read_text(const fs::path& path) {
    std::ifstream in(path, std::ios::binary);
    REQUIRE(in);
    return std::string((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}

}  // namespace

// ---- AC1 ----------------------------------------------------------------------

TEST_CASE("AC1 schema_migrations is created through db.cpp by migrate only (S§4.1, E§6.6)") {
    TempDir dir;
    { auto db = Database::open(dir.db(), OpenMode::CreateIfMissing); }

    SUBCASE("schema_version reads 0 without creating the table") {
        auto db = Database::open(dir.db(), OpenMode::ExistingOnly);
        CHECK(inudoge::db::schema_version(db) == 0);
        CHECK_FALSE(table_exists(db, "schema_migrations"));
    }

    SUBCASE("migrate creates the S§4.1 table even with no migration files") {
        const Result result = migration::run(dir.db(), dir.sql(), 0, fixed_clock());
        CHECK(result.schema_version == 0);
        CHECK(result.applied_count == 0);

        auto db = Database::open(dir.db(), OpenMode::ExistingCheckOnly);
        REQUIRE(table_exists(db, "schema_migrations"));
        auto info = db.prepare(
            "SELECT name, type, \"notnull\", pk FROM pragma_table_info('schema_migrations') "
            "ORDER BY cid;");
        std::vector<std::string> columns;
        while (info.step()) {
            columns.push_back(info.column_text(0) + " " + info.column_text(1) + " " +
                              std::to_string(info.column_int64(2)) + " " +
                              std::to_string(info.column_int64(3)));
        }
        CHECK(columns == std::vector<std::string>{"version INTEGER 0 1", "applied_at TEXT 1 0",
                                                  "checksum TEXT 1 0"});
        CHECK(inudoge::db::schema_version(db) == 0);
    }

    SUBCASE("initialising an existing table keeps its records") {
        dir.write("001_parent.sql", kV1);
        migration::run(dir.db(), dir.sql(), 1, fixed_clock());
        const auto before = history(dir.db());
        auto db = Database::open(dir.db(), OpenMode::ExistingOnly);
        inudoge::db::ensure_schema_migrations(db);
        CHECK(inudoge::db::schema_version(db) == 1);
        CHECK(history(dir.db()) == before);
    }
}

// ---- AC3 ----------------------------------------------------------------------

TEST_CASE("AC3 first migration creates the database, rerun applies nothing (S§4.3, S§9.1)") {
    TempDir dir;
    dir.write("001_parent.sql", kV1);
    dir.write("002_child.sql", kV2);
    dir.write("003_index.sql", kV3);
    dir.write(".gitkeep", "");
    dir.write("README.txt", "not a migration");
    REQUIRE_FALSE(fs::exists(dir.db()));

    const Result first = migration::run(dir.db(), dir.sql(), 3, fixed_clock());
    CHECK(fs::is_regular_file(dir.db()));
    CHECK(first.schema_version == 3);
    CHECK(first.applied_count == 3);

    const auto rows = history(dir.db());
    REQUIRE(rows.size() == 3);
    CHECK(rows[0] == Row{1, kFixedTime, kV1Sha256});
    CHECK(rows[1] == Row{2, kFixedTime, inudoge::sha256::hex_digest(kV2)});
    CHECK(rows[2] == Row{3, kFixedTime, inudoge::sha256::hex_digest(kV3)});
    {
        auto db = Database::open(dir.db(), OpenMode::ExistingOnly);
        CHECK(scalar(db, "SELECT count(*) FROM child;") == 2);
        CHECK(table_exists(db, "child_parent"));
    }

    const Result again = migration::run(dir.db(), dir.sql(), 3, fixed_clock());
    CHECK(again.schema_version == 3);
    CHECK(again.applied_count == 0);
    CHECK(history(dir.db()) == rows);
}

TEST_CASE("AC3 an older database is upgraded with only the new versions (S§4.3, S§4.5)") {
    TempDir dir;
    dir.write("001_parent.sql", kV1);
    dir.write("002_child.sql", kV2);
    REQUIRE(migration::run(dir.db(), dir.sql(), 2, fixed_clock()).applied_count == 2);

    dir.write("003_index.sql", kV3);
    Options later;
    later.applied_at = [] { return std::string("2026-08-17T00:00:00Z"); };
    const Result result = migration::run(dir.db(), dir.sql(), 3, later);
    CHECK(result.schema_version == 3);
    CHECK(result.applied_count == 1);
    const auto rows = history(dir.db());
    REQUIRE(rows.size() == 3);
    CHECK(rows[1].applied_at == kFixedTime);  // earlier records untouched
    CHECK(rows[2] == Row{3, "2026-08-17T00:00:00Z", inudoge::sha256::hex_digest(kV3)});
}

TEST_CASE("AC3 default applied_at is a UTC timestamp in the S§6.3 format") {
    const std::regex format(R"(^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$)");
    CHECK(std::regex_match(migration::utc_now(), format));

    TempDir dir;
    dir.write("001_parent.sql", kV1);
    migration::run(dir.db(), dir.sql(), 1);
    const auto rows = history(dir.db());
    REQUIRE(rows.size() == 1);
    CHECK(std::regex_match(rows[0].applied_at, format));
}

// ---- AC4 ----------------------------------------------------------------------

TEST_CASE("AC4 target version is the compiled-in value, not the newest file (S§4.3, E§6.6)") {
    TempDir dir;
    dir.write("001_parent.sql", kV1);
    dir.write("002_child.sql", kV2);
    dir.write("003_index.sql", kV3);

    SUBCASE("a database above the target returns SCHEMA_TOO_NEW and is not changed") {
        migration::run(dir.db(), dir.sql(), 3, fixed_clock());
        const auto before = history(dir.db());
        CHECK(migration_error([&] { migration::run(dir.db(), dir.sql(), 2, fixed_clock()); }) ==
              kTooNew);
        CHECK(history(dir.db()) == before);
    }

    SUBCASE("files above the target are not executed") {
        const Result result = migration::run(dir.db(), dir.sql(), 2, fixed_clock());
        CHECK(result.schema_version == 2);
        CHECK(result.applied_count == 2);
        auto db = Database::open(dir.db(), OpenMode::ExistingOnly);
        CHECK_FALSE(table_exists(db, "child_parent"));
    }

    SUBCASE("a target the files cannot reach fails before anything is applied") {
        CHECK(migration_error([&] { migration::run(dir.db(), dir.sql(), 4, fixed_clock()); }) ==
              kMigration);
        CHECK(history(dir.db()).empty());
    }
}

// ---- AC5 ----------------------------------------------------------------------

TEST_CASE("AC5 applied files and pending files are checked before any new migration (S§4.3)") {
    TempDir dir;
    dir.write("001_parent.sql", kV1);
    dir.write("002_child.sql", kV2);
    migration::run(dir.db(), dir.sql(), 2, fixed_clock());
    const auto before = history(dir.db());
    dir.write("003_index.sql", kV3);

    auto expect_blocked = [&] {
        CHECK(migration_error([&] { migration::run(dir.db(), dir.sql(), 3, fixed_clock()); }) ==
              kMigration);
        CHECK(history(dir.db()) == before);
        auto db = Database::open(dir.db(), OpenMode::ExistingOnly);
        CHECK_FALSE(table_exists(db, "child_parent"));
    };

    SUBCASE("applied file missing") {
        fs::remove(dir.sql() / "001_parent.sql");
        expect_blocked();
    }
    SUBCASE("applied file modified by one byte") {
        std::string changed = kV1;
        changed.back() = ' ';
        dir.write("001_parent.sql", changed);
        expect_blocked();
    }
    SUBCASE("stored checksum in upper case does not match") {
        {
            auto db = Database::open(dir.db(), OpenMode::ExistingOnly);
            db.exec("UPDATE schema_migrations SET checksum = upper(checksum) WHERE version = 1;");
        }
        CHECK(migration_error([&] { migration::run(dir.db(), dir.sql(), 3, fixed_clock()); }) ==
              kMigration);
    }
    SUBCASE("stored checksum that is not TEXT does not match") {
        {
            auto db = Database::open(dir.db(), OpenMode::ExistingOnly);
            db.exec("UPDATE schema_migrations SET checksum = X'41' WHERE version = 1;");
        }
        CHECK(migration_error([&] { migration::run(dir.db(), dir.sql(), 3, fixed_clock()); }) ==
              kMigration);
    }
    SUBCASE("pending file starting with a UTF-8 BOM") {
        dir.write("003_index.sql", "\xEF\xBB\xBF" + kV3);
        expect_blocked();
    }
    SUBCASE("pending file containing a CR byte") {
        dir.write("003_index.sql", "CREATE INDEX child_parent ON child(parent_id);\r\n");
        expect_blocked();
    }
    SUBCASE("a bad pending file above the target still blocks the run") {
        dir.write("004_later.sql", "SELECT 1;\r\n");
        expect_blocked();
    }
    SUBCASE("a pending file older than the database version") {
        fs::rename(dir.sql() / "003_index.sql", dir.sql() / "003_index.sql.off");
        dir.write("000004_more.sql", "CREATE TABLE more (x INTEGER);\n");
        REQUIRE(migration::run(dir.db(), dir.sql(), 4, fixed_clock()).applied_count == 1);
        fs::rename(dir.sql() / "003_index.sql.off", dir.sql() / "003_index.sql");
        dir.write("005_newer.sql", "CREATE TABLE newer (x INTEGER);\n");
        CHECK(migration_error([&] { migration::run(dir.db(), dir.sql(), 5, fixed_clock()); }) ==
              kMigration);
        auto db = Database::open(dir.db(), OpenMode::ExistingOnly);
        CHECK(inudoge::db::schema_version(db) == 4);
        CHECK_FALSE(table_exists(db, "child_parent"));
        CHECK_FALSE(table_exists(db, "newer"));
    }
}

TEST_CASE("AC5 applied versions are checked only by checksum (S§4.3, S§9.1)") {
    // A record whose file has CRLF and a BOM: the bytes still hash to the stored value.
    TempDir dir;
    const std::string crlf = "\xEF\xBB\xBF" "CREATE TABLE legacy (x INTEGER);\r\n";
    {
        auto db = Database::open(dir.db(), OpenMode::CreateIfMissing);
        inudoge::db::ensure_schema_migrations(db);
        db.exec("CREATE TABLE legacy (x INTEGER);");
        inudoge::db::record_schema_migration(db, 1, kFixedTime, inudoge::sha256::hex_digest(crlf));
    }
    dir.write("001_legacy.sql", crlf);
    dir.write("002_parent.sql", kV1);
    const Result result = migration::run(dir.db(), dir.sql(), 2, fixed_clock());
    CHECK(result.applied_count == 1);
    CHECK(result.schema_version == 2);
}

TEST_CASE("AC5 migration directory and file names (E§2.2, E§4.5, S§4.2)") {
    TempDir dir;

    SUBCASE("missing directory") {
        CHECK(migration_error([&] {
                  migration::run(dir.db(), dir.sql() / "absent", 0, fixed_clock());
              }) == kMigration);
    }
    SUBCASE("two files with the same version") {
        dir.write("001_parent.sql", kV1);
        dir.write("1_other.sql", "CREATE TABLE other (x INTEGER);\n");
        CHECK(migration_error([&] { migration::run(dir.db(), dir.sql(), 1, fixed_clock()); }) ==
              kMigration);
        auto db = Database::open(dir.db(), OpenMode::ExistingOnly);
        CHECK(inudoge::db::schema_version(db) == 0);
        CHECK_FALSE(table_exists(db, "parent"));
        CHECK_FALSE(table_exists(db, "other"));
    }
    SUBCASE(".sql files without a valid version") {
        for (const char* name : {"initial.sql", "001.sql", "001_.sql", "000_zero.sql",
                                 "99999999999999999999_big.sql", "a01_x.sql"}) {
            CAPTURE(name);
            TempDir other;
            other.write(name, "SELECT 1;\n");
            CHECK(migration_error([&] {
                      migration::run(other.db(), other.sql(), 0, fixed_clock());
                  }) == kMigration);
        }
    }
    SUBCASE("scan_directory orders by number, not by name") {
        dir.write("10_ten.sql", "");
        dir.write("9_nine.sql", "");
        dir.write("001_one.sql", "");
        const auto files = migration::scan_directory(dir.sql());
        REQUIRE(files.size() == 3);
        CHECK(files[0].version == 1);
        CHECK(files[1].version == 9);
        CHECK(files[2].version == 10);
    }
}

// ---- AC6 ----------------------------------------------------------------------

TEST_CASE("AC6 each version commits alone; a failure keeps earlier versions (S§4.4, E§4.5)") {
    TempDir dir;
    dir.write("001_parent.sql", kV1);
    // Creates a table, then fails: the table and the version record roll back together.
    dir.write("002_broken.sql",
              "CREATE TABLE half (x INTEGER);\nINSERT INTO missing_table VALUES (1);\n");
    dir.write("003_index.sql", "CREATE TABLE after_failure (x INTEGER);\n");

    CHECK(migration_error([&] { migration::run(dir.db(), dir.sql(), 3, fixed_clock()); }) ==
          kMigration);
    const auto rows = history(dir.db());
    REQUIRE(rows.size() == 1);
    CHECK(rows[0].version == 1);
    auto db = Database::open(dir.db(), OpenMode::ExistingOnly);
    CHECK(inudoge::db::schema_version(db) == 1);
    CHECK(table_exists(db, "parent"));
    CHECK_FALSE(table_exists(db, "half"));
    CHECK_FALSE(table_exists(db, "after_failure"));
    CHECK_FALSE(db.in_transaction());
}

TEST_CASE("AC6 a migration file cannot end its own transaction (S§4.4)") {
    for (const char* control : {"COMMIT;", "END;", "ROLLBACK;", "BEGIN;"}) {
        CAPTURE(control);
        TempDir dir;
        dir.write("001_parent.sql", kV1);
        dir.write("002_sneaky.sql",
                  std::string("CREATE TABLE early (x INTEGER);\n") + control + "\n");
        CHECK(migration_error([&] { migration::run(dir.db(), dir.sql(), 2, fixed_clock()); }) ==
              kMigration);
        auto db = Database::open(dir.db(), OpenMode::ExistingOnly);
        CHECK(inudoge::db::schema_version(db) == 1);
        CHECK_FALSE(table_exists(db, "early"));
    }
}

TEST_CASE("AC6 SQL containing a NUL byte is refused instead of being cut short") {
    TempDir dir;
    dir.write("001_nul.sql",
              std::string("CREATE TABLE a (x INTEGER);\n") + '\0' + "CREATE TABLE b (x);\n");
    CHECK(migration_error([&] { migration::run(dir.db(), dir.sql(), 1, fixed_clock()); }) ==
          kMigration);
    auto db = Database::open(dir.db(), OpenMode::ExistingOnly);
    CHECK_FALSE(table_exists(db, "a"));
    CHECK(inudoge::db::schema_version(db) == 0);
}

TEST_CASE("AC6 a write lock held beyond busy_timeout is a database error (E§2.2, S§2.6)") {
    TempDir dir;
    dir.write("001_parent.sql", kV1);
    migration::run(dir.db(), dir.sql(), 0, fixed_clock());  // creates the database only
    auto holder = Database::open(dir.db(), OpenMode::ExistingOnly);
    WriteTransaction lock(holder);

    const auto start = std::chrono::steady_clock::now();
    bool db_error = false;
    try {
        migration::run(dir.db(), dir.sql(), 1, fixed_clock());
    } catch (const DbError&) {
        db_error = true;
    }
    const auto waited = std::chrono::steady_clock::now() - start;
    CHECK(db_error);
    CHECK(waited >= std::chrono::milliseconds(4500));
    lock.rollback();
    CHECK(inudoge::db::schema_version(holder) == 0);
    CHECK(migration::run(dir.db(), dir.sql(), 1, fixed_clock()).applied_count == 1);
}

// ---- AC7 ----------------------------------------------------------------------

TEST_CASE("AC7 table rebuild switches foreign keys outside the transaction (S§4.4)") {
    TempDir dir;
    dir.write("001_parent.sql", kV1);
    dir.write("002_child.sql", kV2);

    SUBCASE("a correct rebuild succeeds, keeps references and turns foreign keys back on") {
        dir.write("003_rebuild.sql", marked(kRebuildParent));
        auto db = Database::open(dir.db(), OpenMode::CreateIfMissing);
        const Result result = migration::run(db, dir.sql(), 3, fixed_clock());
        CHECK(result.applied_count == 3);
        CHECK(db.foreign_keys_enabled());
        CHECK(db.foreign_key_violations() == 0);
        CHECK(scalar(db, "SELECT count(*) FROM parent;") == 2);
        CHECK(scalar(db, "SELECT count(*) FROM child JOIN parent ON parent.id = child.parent_id;") ==
              2);
        CHECK(table_exists(db, "parent_name"));
        CHECK_FALSE(table_exists(db, "parent_new"));
        // References still enforced after the rebuild.
        CHECK_THROWS_AS(db.exec("INSERT INTO child VALUES (12, 99);"), DbError);
    }

    SUBCASE("the same rebuild without the marker is refused at DROP TABLE") {
        dir.write("003_rebuild.sql", kRebuildParent);
        auto db = Database::open(dir.db(), OpenMode::CreateIfMissing);
        CHECK(migration_error([&] { migration::run(db, dir.sql(), 3, fixed_clock()); }) ==
              kMigration);
        CHECK(inudoge::db::schema_version(db) == 2);
        CHECK(db.foreign_keys_enabled());
        CHECK_FALSE(table_exists(db, "parent_new"));
        CHECK(scalar(db, "SELECT count(*) FROM child;") == 2);
    }

    SUBCASE("an unmarked migration may not drop even an unreferenced table") {
        dir.write("003_drop.sql", "CREATE TABLE scratch (x INTEGER);\nDROP TABLE scratch;\n");
        auto db = Database::open(dir.db(), OpenMode::CreateIfMissing);
        CHECK(migration_error([&] { migration::run(db, dir.sql(), 3, fixed_clock()); }) ==
              kMigration);
        CHECK(inudoge::db::schema_version(db) == 2);
        CHECK_FALSE(table_exists(db, "scratch"));
    }

    SUBCASE("foreign_key_check violations fail the version and restore foreign keys") {
        dir.write("003_rebuild.sql", marked(kRebuildParentLosingRows));
        auto db = Database::open(dir.db(), OpenMode::CreateIfMissing);
        CHECK(migration_error([&] { migration::run(db, dir.sql(), 3, fixed_clock()); }) ==
              kMigration);
        CHECK(db.foreign_keys_enabled());
        CHECK_FALSE(db.in_transaction());
        CHECK(inudoge::db::schema_version(db) == 2);
        CHECK(scalar(db, "SELECT count(*) FROM parent;") == 2);  // rolled back
        CHECK_FALSE(table_exists(db, "parent_new"));
        CHECK(db.foreign_key_violations() == 0);
    }

    SUBCASE("an SQL error during a rebuild also restores foreign keys") {
        dir.write("003_rebuild.sql",
                  marked("CREATE TABLE parent_new (id INTEGER);\nSELECT * FROM nope;\n"));
        auto db = Database::open(dir.db(), OpenMode::CreateIfMissing);
        CHECK(migration_error([&] { migration::run(db, dir.sql(), 3, fixed_clock()); }) ==
              kMigration);
        CHECK(db.foreign_keys_enabled());
        CHECK_FALSE(table_exists(db, "parent_new"));
    }

    SUBCASE("only an exact first line counts as the rebuild marker (S§4.2)") {
        using migration::is_rebuild_migration;
        CHECK(migration::kRebuildMarker == "-- inudoge:rebuild-tables");
        CHECK(is_rebuild_migration(marked(kRebuildParent)));
        CHECK(is_rebuild_migration("-- inudoge:rebuild-tables"));
        CHECK_FALSE(is_rebuild_migration(kRebuildParent));
        CHECK_FALSE(is_rebuild_migration(""));
        CHECK_FALSE(is_rebuild_migration(" -- inudoge:rebuild-tables\n"));
        CHECK_FALSE(is_rebuild_migration("-- inudoge:rebuild-tables \n"));
        CHECK_FALSE(is_rebuild_migration("-- inudoge:rebuild-tables-x\n"));
        CHECK_FALSE(is_rebuild_migration("-- INUDOGE:REBUILD-TABLES\n"));
        CHECK_FALSE(is_rebuild_migration("-- inudoge:rebuild-tables\r\n"));
        CHECK_FALSE(is_rebuild_migration("\n-- inudoge:rebuild-tables\n"));
        CHECK_FALSE(is_rebuild_migration("SELECT 1;\n-- inudoge:rebuild-tables\n"));
    }

    SUBCASE("an unmarked migration runs with foreign keys on") {
        dir.write("003_plain.sql", kV3);
        auto db = Database::open(dir.db(), OpenMode::CreateIfMissing);
        migration::run(db, dir.sql(), 3, fixed_clock());
        CHECK(db.foreign_keys_enabled());
    }
}

TEST_CASE("AC7 foreign keys cannot be switched inside a transaction (S§4.4)") {
    TempDir dir;
    auto db = Database::open(dir.db(), OpenMode::CreateIfMissing);
    db.set_foreign_keys(false);
    CHECK_FALSE(db.foreign_keys_enabled());
    db.set_foreign_keys(true);
    CHECK(db.foreign_keys_enabled());
    WriteTransaction transaction(db);
    CHECK_THROWS_AS(db.set_foreign_keys(false), DbError);
    CHECK(db.foreign_keys_enabled());
}

// ---- AC8 ----------------------------------------------------------------------

TEST_CASE("AC8 sha256.cpp and migration.cpp are in inudoge_core and use only db.h (E§5.6)") {
    const std::string sources = INUDOGE_CORE_SOURCES;
    CHECK(sources.find("src/sha256.cpp") != std::string::npos);
    CHECK(sources.find("src/migration.cpp") != std::string::npos);

    const fs::path root = fs::path(INUDOGE_ENGINE_SOURCE_DIR);
    for (const char* file : {"src/migration.cpp", "include/migration.h", "src/sha256.cpp",
                             "include/sha256.h"}) {
        CAPTURE(file);
        const std::string text = read_text(root / file);
        CHECK(text.find("sqlite3.h") == std::string::npos);
        CHECK(text.find("sqlite3_") == std::string::npos);
    }
}

// ---- TASK-0205: the actual initial migration (S§2.1–2.5) ---------------------

namespace {

const fs::path initial_sql = fs::path(INUDOGE_ENGINE_SOURCE_DIR) / "sql" / "001_initial.sql";
constexpr std::string_view player = "123456789012345678";
constexpr std::string_view other = "123456789012345679";
// kFixedTime is before the default 09:00 UTC reset.
constexpr std::string_view game_day = "2026-08-15";
constexpr std::string_view following_day = "2026-08-16";
constexpr std::string_view next_time = "2026-08-17T02:15:31Z";

Database initial_database(const TempDir& dir) {
    fs::copy_file(initial_sql, dir.sql() / initial_sql.filename());
    migration::run(dir.db(), dir.sql(), EXPECTED_SCHEMA_VERSION, fixed_clock());
    return Database::open(dir.db(), OpenMode::ExistingOnly);
}

void add_player(Database& db, std::string_view user) {
    db.prepare("INSERT INTO users(user_id, created_at, updated_at) VALUES (?1, ?2, ?2)")
        .bind(1, user).bind(2, kFixedTime).run();
}

void collect(Database& db, std::string_view user, std::string_view time) {
    db.prepare("INSERT INTO inventory(user_id, card_id, first_obtained_at) VALUES (?1, '9', ?2)")
        .bind(1, user).bind(2, time).run();
}

void draw(Database& db, std::string_view user, std::string_view day, std::string_view time,
          std::optional<int> rate = 200, int streak = 0, int is_new = 1,
          std::string_view card = "9") {
    auto stmt = db.prepare(
        "INSERT INTO draw_history(user_id, card_id, card_name, series, rarity, draw_day,"
        " drawn_at, ur_rate_bp, non_ur_streak_before, is_new)"
        " VALUES (?1, ?7, 'Sample', 'series_01', 'R', ?2, ?3, ?4, ?5, ?6)");
    stmt.bind(1, user).bind(2, day).bind(3, time);
    if (rate) {
        stmt.bind(4, *rate);
    } else {
        stmt.bind_null(4);
    }
    stmt.bind(5, streak).bind(6, is_new).bind(7, card).run();
}

// A syntax or binding error must not count as a rejected row.
void check_constraint(const std::function<void()>& action) {
    try {
        action();
        FAIL_CHECK("expected SQLITE_CONSTRAINT");
    } catch (const DbError& error) {
        CHECK(error.sqlite_code() == 19);  // SQLITE_CONSTRAINT
    }
}

}  // namespace

TEST_CASE("0205 AC1 only the migration framework owns schema_migrations (S§4.1–4.3)") {
    TempDir dir;
    const auto bytes = read_text(initial_sql);
    CHECK_FALSE(bytes.starts_with("\xEF\xBB\xBF"));
    CHECK(bytes.find('\r') == std::string::npos);
    {
        auto db = Database::open(dir.db(), OpenMode::CreateIfMissing);
        WriteTransaction tx(db);
        db.exec_script(bytes, inudoge::db::DropTables::Refuse);
        CHECK_FALSE(table_exists(db, "schema_migrations"));
        tx.rollback();
    }

    fs::copy_file(initial_sql, dir.sql() / initial_sql.filename());
    const auto first = migration::run(dir.db(), dir.sql(), EXPECTED_SCHEMA_VERSION, fixed_clock());
    CHECK(first.schema_version == 1);
    CHECK(first.applied_count == 1);
    const auto second = migration::run(dir.db(), dir.sql(), EXPECTED_SCHEMA_VERSION, fixed_clock());
    CHECK(second.applied_count == 0);
    const auto rows = history(dir.db());
    REQUIRE(rows.size() == 1);
    CHECK(rows[0].version == 1);
    CHECK(rows[0].checksum == inudoge::sha256::hex_digest(bytes));
}

TEST_CASE("0205 AC2 player defaults and constraints (S§2.2)") {
    TempDir dir;
    auto db = initial_database(dir);
    add_player(db, player);
    auto row = db.prepare("SELECT user_id, total_draws, non_ur_streak, last_draw_day FROM users");
    REQUIRE(row.step());
    CHECK(row.column_text(0) == player);
    CHECK(row.column_int64(1) == 0);
    CHECK(row.column_int64(2) == 0);
    CHECK(row.column_is_null(3));
    CHECK_FALSE(row.step());
    check_constraint([&] { add_player(db, player); });
    for (const auto* sql : {"UPDATE users SET total_draws = -1",
                            "UPDATE users SET total_draws = NULL",
                            "UPDATE users SET non_ur_streak = -1",
                            "UPDATE users SET non_ur_streak = NULL",
                            "UPDATE users SET created_at = NULL",
                            "UPDATE users SET updated_at = NULL"}) {
        CAPTURE(sql);
        check_constraint([&] { db.prepare(sql).run(); });
    }
}

TEST_CASE("0205 AC3 collection identity and cascading foreign keys (S§2.3–2.4)") {
    TempDir dir;
    auto db = initial_database(dir);
    check_constraint([&] { collect(db, player, kFixedTime); });
    check_constraint([&] { draw(db, player, game_day, kFixedTime); });
    for (auto user : {player, other}) {
        add_player(db, user);
        collect(db, user, kFixedTime);
        draw(db, user, game_day, kFixedTime);
    }
    check_constraint([&] { collect(db, player, next_time); });
    db.prepare("INSERT INTO inventory VALUES (?1, '10', ?2)").bind(1, player).bind(2, next_time).run();
    CHECK(scalar(db, "SELECT count(*) FROM inventory") == 3);
    db.prepare("DELETE FROM users WHERE user_id = ?1").bind(1, other).run();
    CHECK(scalar(db, "SELECT count(*) FROM inventory") == 2);
    CHECK(scalar(db, "SELECT count(*) FROM draw_history") == 1);
    CHECK(db.foreign_key_violations() == 0);
    auto row = db.prepare("SELECT first_obtained_at FROM inventory WHERE card_id = '9'");
    REQUIRE(row.step());
    CHECK(row.column_text(0) == kFixedTime);
}

TEST_CASE("0205 AC4 persisted snapshot, streak and first-acquisition flag (S§2.4, C§9.4)") {
    TempDir dir;
    {
        auto db = initial_database(dir);
        add_player(db, player);
        collect(db, player, kFixedTime);
        check_constraint([&] { draw(db, player, game_day, kFixedTime, 200, -1); });
        check_constraint([&] { draw(db, player, game_day, kFixedTime, 200, 0, 2); });
        draw(db, player, game_day, kFixedTime, 200, 49);
        db.prepare("DELETE FROM draw_history").run();
        draw(db, player, following_day, next_time, 400, 50, 0);
    }
    auto db = Database::open(dir.db(), OpenMode::ExistingOnly);
    auto row = db.prepare(
        "SELECT h.id, h.user_id, h.card_id, h.card_name, h.series, h.rarity, h.draw_day,"
        " h.drawn_at, h.ur_rate_bp, h.non_ur_streak_before, h.is_new, i.first_obtained_at"
        " FROM draw_history h JOIN users USING(user_id) JOIN inventory i USING(user_id, card_id)");
    REQUIRE(row.step());
    CHECK(row.column_int64(0) == 2);
    CHECK(row.column_text(1) == player);
    CHECK(row.column_text(2) == "9");
    CHECK(row.column_text(3) == "Sample");
    CHECK(row.column_text(4) == "series_01");
    CHECK(row.column_text(5) == "R");
    CHECK(row.column_text(6) == following_day);
    CHECK(row.column_text(7) == next_time);
    CHECK(row.column_int64(8) == 400);
    CHECK(row.column_int64(9) == 50);
    CHECK(row.column_int64(10) == 0);
    CHECK(row.column_text(11) == kFixedTime);
}

TEST_CASE("0205 AC5 history probability is required and bounded (S§6.2, S§9.1)") {
    TempDir dir;
    auto db = initial_database(dir);
    add_player(db, player);
    CHECK(scalar(db, "SELECT count(*) FROM pragma_table_info('draw_history')"
                     " WHERE name = 'ur_rate_bp' AND type = 'INTEGER' AND [notnull] = 1") == 1);
    check_constraint([&] { draw(db, player, game_day, kFixedTime, -1); });
    check_constraint([&] { draw(db, player, game_day, kFixedTime, 10001); });
    check_constraint([&] { draw(db, player, game_day, kFixedTime, std::nullopt); });
    for (int rate : {0, 200, 10000}) {
        CAPTURE(rate);
        WriteTransaction tx(db);
        draw(db, player, game_day, kFixedTime, rate);
        CHECK(scalar(db, "SELECT ur_rate_bp FROM draw_history") == rate);
        tx.rollback();
    }
}

TEST_CASE("0205 AC6 history index order and one draw per player per game day (S§2.5)") {
    TempDir dir;
    auto db = initial_database(dir);
    CHECK(scalar(db, "SELECT count(*) FROM pragma_index_list('draw_history')"
                     " WHERE name = 'idx_draw_history_user_day' AND [unique] = 1") == 1);
    auto keys = db.prepare("SELECT name, [desc] FROM pragma_index_xinfo(?1)"
                           " WHERE [key] ORDER BY seqno");
    for (bool daily : {false, true}) {
        keys.bind(1, daily ? "idx_draw_history_user_day" : "idx_draw_history_user_time");
        REQUIRE(keys.step());
        CHECK(keys.column_text(0) == "user_id");
        CHECK(keys.column_int64(1) == 0);
        REQUIRE(keys.step());
        CHECK(keys.column_text(0) == (daily ? "draw_day" : "drawn_at"));
        CHECK(keys.column_int64(1) == (daily ? 0 : 1));
        CHECK_FALSE(keys.step());
        keys.reset();
    }
    add_player(db, player);
    add_player(db, other);
    draw(db, player, game_day, kFixedTime);
    check_constraint([&] { draw(db, player, game_day, "2026-08-16T02:16:00Z"); });
    draw(db, other, game_day, kFixedTime);
    draw(db, player, following_day, next_time, 200, 1, 0);
    CHECK(scalar(db, "SELECT count(*) FROM draw_history") == 3);
}

// ---- TASK-0206: integrity across transactions and migrations ----------------

namespace {

// Fixed rows for storage tests only. No game clock, sampling or protocol involved.
void seed_player(Database& db) {
    WriteTransaction tx(db);
    add_player(db, player);
    db.prepare("UPDATE users SET total_draws = 1, non_ur_streak = 1, last_draw_day = ?1"
               " WHERE user_id = ?2").bind(1, game_day).bind(2, player).run();
    collect(db, player, kFixedTime);
    draw(db, player, game_day, kFixedTime);
    tx.commit();
}

void check_seed(Database& db) {
    CHECK(scalar(db, "SELECT count(*) FROM users") == 1);
    CHECK(scalar(db, "SELECT count(*) FROM inventory") == 1);
    CHECK(scalar(db, "SELECT count(*) FROM draw_history") == 1);
    auto row = db.prepare(
        "SELECT total_draws, non_ur_streak, last_draw_day, created_at, updated_at,"
        " first_obtained_at, draw_day, drawn_at, ur_rate_bp, non_ur_streak_before, is_new"
        " FROM users JOIN inventory USING(user_id) JOIN draw_history USING(user_id, card_id)"
        " WHERE user_id = ?1 AND card_id = '9'");
    row.bind(1, player);
    REQUIRE(row.step());
    CHECK(row.column_int64(0) == 1);
    CHECK(row.column_int64(1) == 1);
    CHECK(row.column_text(2) == game_day);
    CHECK(row.column_text(3) == kFixedTime);
    CHECK(row.column_text(4) == kFixedTime);
    CHECK(row.column_text(5) == kFixedTime);
    CHECK(row.column_text(6) == game_day);
    CHECK(row.column_text(7) == kFixedTime);
    CHECK(row.column_int64(8) == 200);
    CHECK(row.column_int64(9) == 0);
    CHECK(row.column_int64(10) == 1);
}

}  // namespace

TEST_CASE("0206 AC1 a write probe preserves player data, migration records and WAL (S§9.1)") {
    TempDir dir;
    auto writer = initial_database(dir);
    seed_player(writer);
    const auto before = history(dir.db());
    auto probe = Database::open(dir.db(), OpenMode::ExistingCheckOnly);
    REQUIRE(probe.journal_mode() == "wal");
    probe.probe_writable();
    CHECK_FALSE(probe.in_transaction());
    CHECK(probe.journal_mode() == "wal");
    CHECK(history(dir.db()) == before);
    check_seed(probe);
    WriteTransaction tx(writer);
    tx.rollback();
}

TEST_CASE("0206 AC2 failed history insert rolls back all preceding writes (S§3.1, S§9.1)") {
    TempDir dir;
    auto db = initial_database(dir);
    auto reader = Database::open(dir.db(), OpenMode::ExistingCheckOnly);
    // Fail only the last write, after the user and inventory changes are visible locally.
    db.exec("CREATE TEMP TRIGGER reject_history BEFORE INSERT ON draw_history"
            " BEGIN SELECT RAISE(ABORT, 'history unavailable'); END;");
    SUBCASE("first draw leaves no new player") {
        check_constraint([&] { seed_player(db); });
        CHECK_FALSE(db.in_transaction());
        CHECK(scalar(reader, "SELECT count(*) FROM users") == 0);
        CHECK(scalar(reader, "SELECT count(*) FROM inventory") == 0);
        CHECK(scalar(reader, "SELECT count(*) FROM draw_history") == 0);
    }
    SUBCASE("existing player keeps the previous counters, collection and history") {
        // The trigger is local to the failing connection.
        auto setup = Database::open(dir.db(), OpenMode::ExistingOnly);
        seed_player(setup);
        check_seed(reader);
        check_constraint([&] {
            WriteTransaction tx(db);
            db.prepare("UPDATE users SET total_draws = 2, non_ur_streak = 2,"
                       " last_draw_day = ?1, updated_at = ?2 WHERE user_id = ?3")
                .bind(1, following_day).bind(2, next_time).bind(3, player).run();
            db.prepare("INSERT INTO inventory VALUES (?1, '10', ?2)")
                .bind(1, player).bind(2, next_time).run();
            REQUIRE(scalar(db, "SELECT count(*) FROM inventory") == 2);
            REQUIRE(scalar(db, "SELECT total_draws FROM users") == 2);
            draw(db, player, following_day, next_time, 200, 1, 1, "10");
            tx.commit();
        });
        CHECK_FALSE(db.in_transaction());
        check_seed(reader);
    }
}

TEST_CASE("0206 AC3 a repeated card keeps its first timestamp and both integer rates (S§9.1)") {
    TempDir dir;
    auto db = initial_database(dir);
    seed_player(db);
    WriteTransaction tx(db);
    db.prepare("UPDATE users SET total_draws = 2, non_ur_streak = 2,"
               " last_draw_day = ?1, updated_at = ?2 WHERE user_id = ?3")
        .bind(1, following_day).bind(2, next_time).bind(3, player).run();
    db.prepare("INSERT OR IGNORE INTO inventory(user_id, card_id, first_obtained_at)"
               " VALUES (?1, '9', ?2)").bind(1, player).bind(2, next_time).run();
    CHECK(scalar(db, "SELECT changes()") == 0);
    draw(db, player, following_day, next_time, 250, 1, 0);
    tx.commit();

    auto reader = Database::open(dir.db(), OpenMode::ExistingCheckOnly);
    CHECK(scalar(reader, "SELECT total_draws FROM users") == 2);
    CHECK(scalar(reader, "SELECT non_ur_streak FROM users") == 2);
    CHECK(scalar(reader, "SELECT count(*) FROM inventory") == 1);
    auto rows = reader.prepare(
        "SELECT first_obtained_at, draw_day, ur_rate_bp, is_new FROM draw_history"
        " JOIN inventory USING(user_id, card_id) ORDER BY id");
    REQUIRE(rows.step());
    CHECK(rows.column_text(0) == kFixedTime);
    CHECK(rows.column_text(1) == game_day);
    CHECK(rows.column_int64(2) == 200);
    CHECK(rows.column_int64(3) == 1);
    REQUIRE(rows.step());
    CHECK(rows.column_text(0) == kFixedTime);
    CHECK(rows.column_text(1) == following_day);
    CHECK(rows.column_int64(2) == 250);
    CHECK(rows.column_int64(3) == 0);
    CHECK_FALSE(rows.step());
}

TEST_CASE("0206 AC4 rerun and preflight failures preserve a populated database (S§4.3)") {
    TempDir dir;
    auto db = initial_database(dir);
    seed_player(db);
    const auto before = history(dir.db());
    REQUIRE(before.size() == 1);
    // Independent sha256sum of the immutable 001_initial.sql bytes (S§4.3).
    CHECK(before[0].checksum == "a5c1ec405ef2564e4304e188a0692b418a8e3a42e1e6baf3ac92bdfd1eea9f10");
    CHECK(migration::run(db, dir.sql(), EXPECTED_SCHEMA_VERSION, fixed_clock()).applied_count == 0);
    dir.write("002_pending.sql", "DELETE FROM users;\n");
    SUBCASE("changed applied file") {
        dir.write("001_initial.sql", read_text(initial_sql) + "\n");
    }
    SUBCASE("invalid pending file after a valid one") {
        dir.write("003_invalid.sql", "SELECT 1;\r\n");
    }
    CHECK(migration_error([&] { migration::run(db, dir.sql(), 2, fixed_clock()); }) == kMigration);
    CHECK(history(dir.db()) == before);
    check_seed(db);
}

TEST_CASE("0206 AC5 rebuilding users protects both cascading child tables (S§4.4)") {
    TempDir dir;
    auto db = initial_database(dir);
    seed_player(db);
    const auto before = history(dir.db());
    REQUIRE(before.size() == 1);
    // Synthetic version 2. Dropping users with foreign keys enabled would cascade
    // to inventory and draw_history, so only the marked file may run.
    const std::string rebuild =
        "CREATE TABLE users_new (user_id TEXT PRIMARY KEY,"
        " total_draws INTEGER NOT NULL DEFAULT 0 CHECK(total_draws >= 0),"
        " non_ur_streak INTEGER NOT NULL DEFAULT 0 CHECK(non_ur_streak >= 0),"
        " last_draw_day TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);"
        "INSERT INTO users_new SELECT * FROM users;"
        "DROP TABLE users;"
        "ALTER TABLE users_new RENAME TO users;";
    SUBCASE("valid rebuild and rerun") {
        dir.write("002_rebuild.sql", marked(rebuild));
        const auto result = migration::run(db, dir.sql(), 2, fixed_clock());
        CHECK(result.applied_count == 1);
        CHECK(result.schema_version == 2);
        CHECK(migration::run(db, dir.sql(), 2, fixed_clock()).applied_count == 0);
        const auto after = history(dir.db());
        REQUIRE(after.size() == 2);
        CHECK(after.front() == before.front());
    }
    SUBCASE("orphaned rows abort the rebuild") {
        dir.write("002_rebuild.sql", marked(rebuild + "DELETE FROM users;"));
        CHECK(migration_error([&] { migration::run(db, dir.sql(), 2, fixed_clock()); }) ==
              kMigration);
        CHECK(history(dir.db()) == before);
    }
    SUBCASE("an unmarked rebuild is refused instead of cascading (review R1)") {
        dir.write("002_rebuild.sql", rebuild);
        CHECK(migration_error([&] { migration::run(db, dir.sql(), 2, fixed_clock()); }) ==
              kMigration);
        CHECK(history(dir.db()) == before);
        CHECK_FALSE(table_exists(db, "users_new"));
    }
    CHECK_FALSE(db.in_transaction());
    CHECK(db.foreign_keys_enabled());
    CHECK(db.foreign_key_violations() == 0);
    check_constraint([&] { collect(db, other, next_time); });
    check_constraint([&] { draw(db, other, following_day, next_time); });
    auto reader = Database::open(dir.db(), OpenMode::ExistingCheckOnly);
    check_seed(reader);
}

TEST_CASE("0206 AC6 failed version insert rolls back DDL and data, then retry resumes (S§4.4)") {
    TempDir dir;
    auto db = initial_database(dir);
    seed_player(db);
    const auto before = history(dir.db());
    REQUIRE(before.size() == 1);
    dir.write("002_keep.sql", "CREATE TABLE kept(x INTEGER);");
    dir.write("003_fail.sql", "CREATE TABLE rolled_back(x INTEGER); DELETE FROM users;");
    dir.write("004_later.sql", "CREATE TABLE later(x INTEGER);");
    db.exec("CREATE TEMP TRIGGER reject_version BEFORE INSERT ON schema_migrations"
            " WHEN NEW.version = 3 BEGIN SELECT RAISE(ABORT, 'version unavailable'); END;");
    CHECK(migration_error([&] { migration::run(db, dir.sql(), 4, fixed_clock()); }) == kMigration);
    CHECK_FALSE(db.in_transaction());
    const auto partial = history(dir.db());
    REQUIRE(partial.size() == 2);
    CHECK(partial.front() == before.front());
    CHECK(partial.back().version == 2);
    CHECK(table_exists(db, "kept"));
    CHECK_FALSE(table_exists(db, "rolled_back"));
    CHECK_FALSE(table_exists(db, "later"));
    check_seed(db);

    db.exec("DROP TRIGGER reject_version;");
    const auto result = migration::run(db, dir.sql(), 4, fixed_clock());
    CHECK(result.applied_count == 2);
    CHECK(result.schema_version == 4);
    CHECK(table_exists(db, "rolled_back"));
    CHECK(table_exists(db, "later"));
    CHECK(scalar(db, "SELECT count(*) FROM users") == 0);
    const auto complete = history(dir.db());
    REQUIRE(complete.size() == 4);
    CHECK(complete[0] == partial[0]);
    CHECK(complete[1] == partial[1]);
}
