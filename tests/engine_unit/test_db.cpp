// TASK-0202: db.h / db.cpp connection, PRAGMA and transaction wrapper.
// Each test uses its own temporary directory; no production data is touched.
// Raw SQLite calls below only prepare or inspect fixtures from the outside.

#include <doctest/doctest.h>

#include <sqlite3.h>

#include <atomic>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <functional>
#include <limits>
#include <random>
#include <string>

#include "build_info.h"
#include "db.h"

#if !defined(_WIN32)
#include <unistd.h>
#endif

namespace fs = std::filesystem;
using inudoge::db::Database;
using inudoge::db::DbError;
using inudoge::db::OpenMode;
using inudoge::db::WriteTransaction;

namespace {

class TempDir {
public:
    TempDir() {
        static std::atomic<int> counter{0};
        std::random_device rd;
        path_ = fs::temp_directory_path() /
                ("inudoge_db_test_" + std::to_string(rd()) + "_" + std::to_string(counter++));
        fs::create_directories(path_);
    }
    ~TempDir() {
        std::error_code ec;
        fs::permissions(path_, fs::perms::owner_all, fs::perm_options::add, ec);
        for (const auto& entry : fs::directory_iterator(path_, ec)) {
            fs::permissions(entry.path(), fs::perms::owner_all, fs::perm_options::add, ec);
        }
        fs::remove_all(path_, ec);
    }
    const fs::path& path() const { return path_; }
    fs::path file(const std::string& name) const { return path_ / name; }

private:
    fs::path path_;
};

// Creates a database outside db.cpp in the default rollback-journal ("delete") mode.
void create_raw_db(const fs::path& path, const char* sql = "CREATE TABLE t(x INTEGER);") {
    sqlite3* db = nullptr;
    REQUIRE(sqlite3_open_v2(path.string().c_str(), &db,
                            SQLITE_OPEN_READWRITE | SQLITE_OPEN_CREATE, nullptr) == SQLITE_OK);
    REQUIRE(sqlite3_exec(db, sql, nullptr, nullptr, nullptr) == SQLITE_OK);
    sqlite3_close(db);
}

// Reads the persisted journal mode with an independent connection.
std::string raw_journal_mode(const fs::path& path) {
    sqlite3* db = nullptr;
    REQUIRE(sqlite3_open_v2(path.string().c_str(), &db, SQLITE_OPEN_READONLY, nullptr) ==
            SQLITE_OK);
    sqlite3_stmt* stmt = nullptr;
    REQUIRE(sqlite3_prepare_v2(db, "PRAGMA journal_mode;", -1, &stmt, nullptr) == SQLITE_OK);
    REQUIRE(sqlite3_step(stmt) == SQLITE_ROW);
    std::string mode = reinterpret_cast<const char*>(sqlite3_column_text(stmt, 0));
    sqlite3_finalize(stmt);
    sqlite3_close(db);
    return mode;
}

std::int64_t scalar(Database& db, const char* sql) {
    auto stmt = db.prepare(sql);
    REQUIRE(stmt.step());
    return stmt.column_int64(0);
}

int db_error_code(const std::function<void()>& action) {
    try {
        action();
    } catch (const DbError& error) {
        return error.sqlite_code();
    }
    return -1;
}

bool can_test_readonly_files() {
#if defined(_WIN32)
    return false;
#else
    return geteuid() != 0;  // root ignores file permission bits
#endif
}

void make_readonly(const fs::path& path) {
    fs::permissions(path, fs::perms::owner_read | fs::perms::group_read | fs::perms::others_read,
                    fs::perm_options::replace);
}

}  // namespace

TEST_CASE("AC1 open modes: only CreateIfMissing may create the database (E§5.6, S§2.6)") {
    TempDir dir;
    const fs::path path = dir.file("inudoge.db");

    SUBCASE("ExistingOnly and ExistingCheckOnly fail on a missing file and leave nothing") {
        for (OpenMode mode : {OpenMode::ExistingOnly, OpenMode::ExistingCheckOnly}) {
            CHECK(db_error_code([&] { Database::open(path, mode); }) == SQLITE_CANTOPEN);
            CHECK_FALSE(fs::exists(path));
            CHECK_FALSE(fs::exists(dir.file("inudoge.db-wal")));
            CHECK_FALSE(fs::exists(dir.file("inudoge.db-shm")));
        }
        CHECK(fs::is_empty(dir.path()));
    }

    SUBCASE("CreateIfMissing creates the file, after which the other modes can open it") {
        { auto db = Database::open(path, OpenMode::CreateIfMissing); }
        CHECK(fs::is_regular_file(path));
        CHECK_NOTHROW(Database::open(path, OpenMode::ExistingOnly));
        CHECK_NOTHROW(Database::open(path, OpenMode::ExistingCheckOnly));
    }

    SUBCASE("an empty path is rejected instead of opening a temporary database") {
        for (OpenMode mode :
             {OpenMode::CreateIfMissing, OpenMode::ExistingOnly, OpenMode::ExistingCheckOnly}) {
            CHECK(db_error_code([&] { Database::open(fs::path(), mode); }) == SQLITE_CANTOPEN);
        }
    }
}

TEST_CASE("AC2 every connection enables foreign keys and a 5000 ms busy timeout (S§2.6)") {
    TempDir dir;
    const fs::path path = dir.file("inudoge.db");
    {
        auto db = Database::open(path, OpenMode::CreateIfMissing);
        db.exec(
            "CREATE TABLE parent(id INTEGER PRIMARY KEY);"
            "CREATE TABLE child(parent_id INTEGER NOT NULL REFERENCES parent(id));"
            "INSERT INTO parent(id) VALUES (1);");
    }

    for (OpenMode mode :
         {OpenMode::CreateIfMissing, OpenMode::ExistingOnly, OpenMode::ExistingCheckOnly}) {
        CAPTURE(static_cast<int>(mode));
        auto db = Database::open(path, mode);
        CHECK(scalar(db, "PRAGMA foreign_keys;") == 1);
        CHECK(scalar(db, "PRAGMA busy_timeout;") == inudoge::db::kBusyTimeoutMs);
        CHECK(inudoge::db::kBusyTimeoutMs == 5000);
        CHECK_NOTHROW(db.exec("INSERT INTO child(parent_id) VALUES (1);"));
        CHECK(db_error_code([&] { db.exec("INSERT INTO child(parent_id) VALUES (2);"); }) ==
              SQLITE_CONSTRAINT);
    }
}

TEST_CASE("AC3 WAL is enabled for migrate and business connections, health only queries it "
          "(S§2.6, E§4.4)") {
    TempDir dir;

    SUBCASE("CreateIfMissing leaves the new database in WAL mode") {
        const fs::path path = dir.file("new.db");
        {
            auto db = Database::open(path, OpenMode::CreateIfMissing);
            CHECK(db.journal_mode() == "wal");
        }
        CHECK(raw_journal_mode(path) == "wal");
    }

    SUBCASE("ExistingOnly switches an existing rollback-journal database to WAL") {
        const fs::path path = dir.file("old.db");
        create_raw_db(path);
        REQUIRE(raw_journal_mode(path) == "delete");
        {
            auto db = Database::open(path, OpenMode::ExistingOnly);
            CHECK(db.journal_mode() == "wal");
        }
        CHECK(raw_journal_mode(path) == "wal");
    }

    SUBCASE("ExistingCheckOnly reports the mode without changing it") {
        const fs::path path = dir.file("check.db");
        create_raw_db(path);
        {
            auto db = Database::open(path, OpenMode::ExistingCheckOnly);
            CHECK(db.journal_mode() == "delete");
        }
        CHECK(raw_journal_mode(path) == "delete");
    }

    SUBCASE("a business connection that cannot enable WAL fails") {
        if (!can_test_readonly_files()) {
            MESSAGE("skipped: needs POSIX file permissions and a non-root user");
            return;
        }
        const fs::path path = dir.file("readonly.db");
        create_raw_db(path);
        make_readonly(path);
        CHECK_THROWS_AS(Database::open(path, OpenMode::ExistingOnly), DbError);
        CHECK(raw_journal_mode(path) == "delete");
    }
}

TEST_CASE("AC4 prepared statements bind and read typed values; SQL errors throw (E§5.6)") {
    TempDir dir;
    auto db = Database::open(dir.file("inudoge.db"), OpenMode::CreateIfMissing);
    db.exec("CREATE TABLE v(i INTEGER, s TEXT, n INTEGER); CREATE TABLE w(x INTEGER);");

    const std::int64_t big = std::numeric_limits<std::int64_t>::max();
    const std::int64_t small = std::numeric_limits<std::int64_t>::min();
    const std::string text = "柴犬 inudoge";
    {
        auto insert = db.prepare("INSERT INTO v(i, s, n) VALUES (?1, ?2, ?3);");
        insert.bind(1, big).bind(2, std::string_view(text)).bind_null(3);
        insert.run();
        insert.reset();
        insert.bind(1, small).bind(2, std::string_view("")).bind(3, std::int64_t{0});
        insert.run();
    }

    auto select = db.prepare("SELECT i, s, n FROM v ORDER BY rowid;");
    CHECK(select.column_count() == 3);
    REQUIRE(select.step());
    CHECK(select.column_int64(0) == big);
    CHECK(select.column_text(1) == text);
    CHECK(select.column_is_null(2));
    CHECK(db_error_code([&] { select.column_int64(2); }) == SQLITE_MISMATCH);
    CHECK(db_error_code([&] { select.column_int64(1); }) == SQLITE_MISMATCH);
    CHECK(db_error_code([&] { select.column_text(0); }) == SQLITE_MISMATCH);
    REQUIRE(select.step());
    CHECK(select.column_int64(0) == small);
    CHECK(select.column_text(1).empty());
    CHECK(select.column_int64(2) == 0);
    CHECK_FALSE(select.step());

    CHECK(db_error_code([&] { db.prepare("SELECT 1; SELECT 2;"); }) == SQLITE_MISUSE);
    CHECK(db_error_code([&] { db.prepare("   "); }) == SQLITE_MISUSE);
    CHECK(db_error_code([&] { db.prepare("SELEC 1;"); }) == SQLITE_ERROR);
    CHECK(db_error_code([&] { db.prepare("SELECT * FROM missing_table;"); }) == SQLITE_ERROR);
    CHECK(db_error_code([&] { db.exec("NOT SQL;"); }) == SQLITE_ERROR);
    CHECK(db_error_code([&] { db.prepare("SELECT 1;").run(); }) == SQLITE_MISUSE);
    CHECK(db_error_code([&] { db.prepare("SELECT ?1;").bind(2, std::int64_t{1}); }) ==
          SQLITE_RANGE);

    // exec runs several statements at once (as a migration file would).
    db.exec("INSERT INTO w VALUES (1); INSERT INTO w VALUES (2);");
    CHECK(scalar(db, "SELECT COUNT(*) FROM w;") == 2);
}

TEST_CASE("AC5 write transactions use BEGIN IMMEDIATE and leave no partial writes "
          "(S§3.1, S§2.6, C§10.2)") {
    TempDir dir;
    const fs::path path = dir.file("inudoge.db");
    {
        auto db = Database::open(path, OpenMode::CreateIfMissing);
        db.exec("CREATE TABLE t(x INTEGER NOT NULL);");
    }
    auto db = Database::open(path, OpenMode::ExistingOnly);
    auto other = Database::open(path, OpenMode::ExistingOnly);

    SUBCASE("commit persists for other connections") {
        {
            WriteTransaction tx(db);
            CHECK(db.in_transaction());
            db.exec("INSERT INTO t VALUES (1);");
            tx.commit();
            CHECK_FALSE(tx.active());
        }
        CHECK_FALSE(db.in_transaction());
        CHECK(scalar(other, "SELECT COUNT(*) FROM t;") == 1);
    }

    SUBCASE("explicit rollback and destruction both discard every write") {
        {
            WriteTransaction tx(db);
            db.exec("INSERT INTO t VALUES (1);");
            tx.rollback();
        }
        try {
            WriteTransaction tx(db);
            db.exec("INSERT INTO t VALUES (2);");
            db.exec("INSERT INTO t VALUES (NULL);");  // fails mid-transaction
            tx.commit();
            FAIL("constraint violation expected");
        } catch (const DbError& error) {
            CHECK(error.sqlite_code() == SQLITE_CONSTRAINT);
        }
        CHECK_FALSE(db.in_transaction());
        CHECK(scalar(db, "SELECT COUNT(*) FROM t;") == 0);
        CHECK(scalar(other, "SELECT COUNT(*) FROM t;") == 0);
    }

    SUBCASE("commit after a finished transaction is refused") {
        WriteTransaction tx(db);
        tx.commit();
        CHECK(db_error_code([&] { tx.commit(); }) == SQLITE_MISUSE);
    }

    SUBCASE("BEGIN IMMEDIATE takes the write lock; a second writer waits the full timeout, "
            "then fails with SQLITE_BUSY") {
        WriteTransaction holder(db);
        const auto start = std::chrono::steady_clock::now();
        CHECK(db_error_code([&] { WriteTransaction blocked(other); }) == SQLITE_BUSY);
        const auto waited = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::steady_clock::now() - start);
        CHECK(waited.count() >= 4500);
        CHECK_FALSE(other.in_transaction());
        holder.rollback();

        const auto again = std::chrono::steady_clock::now();
        WriteTransaction next(other);
        CHECK(std::chrono::steady_clock::now() - again < std::chrono::seconds(1));
        next.commit();
    }
}

TEST_CASE("AC6 write permission probe: read-only flag, BEGIN IMMEDIATE, immediate ROLLBACK "
          "(E§4.4, E§12.2, S§9.1, C§9.2)") {
    TempDir dir;
    const fs::path path = dir.file("inudoge.db");
    {
        auto db = Database::open(path, OpenMode::CreateIfMissing);
        db.exec("CREATE TABLE t(x INTEGER); INSERT INTO t VALUES (7);");
    }

    SUBCASE("a normal probe changes nothing and releases the write lock at once") {
        auto health = Database::open(path, OpenMode::ExistingCheckOnly);
        CHECK_FALSE(health.is_readonly());
        CHECK_NOTHROW(health.probe_writable());
        CHECK_FALSE(health.in_transaction());
        CHECK(health.journal_mode() == "wal");
        CHECK(scalar(health, "SELECT COUNT(*) FROM t;") == 1);

        auto other = Database::open(path, OpenMode::ExistingOnly);
        const auto start = std::chrono::steady_clock::now();
        WriteTransaction tx(other);
        CHECK(std::chrono::steady_clock::now() - start < std::chrono::seconds(1));
        tx.commit();
    }

    SUBCASE("the probe does not change a rollback-journal database's mode") {
        const fs::path legacy = dir.file("legacy.db");
        create_raw_db(legacy);
        {
            auto health = Database::open(legacy, OpenMode::ExistingCheckOnly);
            CHECK_NOTHROW(health.probe_writable());
        }
        CHECK(raw_journal_mode(legacy) == "delete");
    }

    SUBCASE("BEGIN IMMEDIATE fails when another connection holds the write lock too long") {
        auto writer = Database::open(path, OpenMode::ExistingOnly);
        WriteTransaction holder(writer);
        auto health = Database::open(path, OpenMode::ExistingCheckOnly);
        CHECK(db_error_code([&] { health.probe_writable(); }) == SQLITE_BUSY);
        CHECK_FALSE(health.in_transaction());
    }

    SUBCASE("a read-only connection fails at the read-only flag check") {
        if (!can_test_readonly_files()) {
            MESSAGE("skipped: needs POSIX file permissions and a non-root user");
            return;
        }
        const fs::path legacy = dir.file("readonly.db");
        create_raw_db(legacy);
        make_readonly(legacy);
        auto health = Database::open(legacy, OpenMode::ExistingCheckOnly);
        CHECK(health.is_readonly());
        CHECK(db_error_code([&] { health.probe_writable(); }) == SQLITE_READONLY);
        CHECK_FALSE(health.in_transaction());
    }
}

TEST_CASE("AC7 db.cpp is part of inudoge_core (E§5.1, E§5.6)") {
    const std::string sources = INUDOGE_CORE_SOURCES;
    CHECK(sources.find("src/db.cpp") != std::string::npos);
}
