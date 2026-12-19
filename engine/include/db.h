#pragma once

// E§5.6, S§2.6: the only gateway to SQLite. Operation modules and migration.cpp
// use this header and never call the SQLite C API directly, so it deliberately
// does not include <sqlite3.h>.

#include <cstdint>
#include <filesystem>
#include <stdexcept>
#include <string>
#include <string_view>

struct sqlite3;
struct sqlite3_stmt;

namespace inudoge::db {

// Any open, PRAGMA, prepare, step or transaction failure, including a lock wait
// that exceeds busy_timeout. Callers map it to the protocol code DB_ERROR (E§2.2).
class DbError : public std::runtime_error {
public:
    DbError(int sqlite_code, const std::string& message);
    // Primary SQLite result code, e.g. 5 for SQLITE_BUSY, 8 for SQLITE_READONLY.
    int sqlite_code() const noexcept { return sqlite_code_; }

private:
    int sqlite_code_;
};

// How a connection is opened (E§5.6 table, S§2.6).
enum class OpenMode {
    // migrate only: SQLITE_OPEN_READWRITE | SQLITE_OPEN_CREATE, then enable WAL.
    CreateIfMissing,
    // draw, profile, inventory: SQLITE_OPEN_READWRITE without CREATE, then enable WAL.
    ExistingOnly,
    // health: SQLITE_OPEN_READWRITE without CREATE; the journal mode is only queried,
    // never changed (E§4.4).
    ExistingCheckOnly,
};

inline constexpr int kBusyTimeoutMs = 5000;

class Database;

// A single prepared statement. Must not outlive the Database that prepared it.
class Statement {
public:
    Statement(const Statement&) = delete;
    Statement& operator=(const Statement&) = delete;
    Statement(Statement&& other) noexcept;
    Statement& operator=(Statement&& other) noexcept;
    ~Statement();

    // Parameter indexes start at 1, as in SQLite.
    Statement& bind(int index, std::int64_t value);
    Statement& bind(int index, std::string_view value);
    Statement& bind_null(int index);

    // Returns true when a row is available, false when the statement is done.
    bool step();
    // Runs a statement that must not return rows.
    void run();
    // Resets the statement and clears its bindings for reuse.
    void reset();

    int column_count() const;
    bool column_is_null(int column) const;
    // Throws DbError unless the stored value is an INTEGER.
    std::int64_t column_int64(int column) const;
    // Throws DbError unless the stored value is TEXT.
    std::string column_text(int column) const;

private:
    friend class Database;
    Statement(sqlite3* db, sqlite3_stmt* stmt) noexcept : db_(db), stmt_(stmt) {}
    void check_bind(int rc, int index);

    sqlite3* db_ = nullptr;
    sqlite3_stmt* stmt_ = nullptr;
};

class Database {
public:
    // Opens DB_PATH with sqlite3_open_v2, then applies S§2.6 to the connection:
    // foreign_keys = ON, busy_timeout = 5000 and, except for ExistingCheckOnly,
    // journal_mode = WAL confirmed to return "wal". Throws DbError on failure;
    // a failed open leaves no new file behind when CREATE is not allowed.
    static Database open(const std::filesystem::path& path, OpenMode mode);

    Database(const Database&) = delete;
    Database& operator=(const Database&) = delete;
    Database(Database&& other) noexcept;
    Database& operator=(Database&& other) noexcept;
    ~Database();

    // Executes one or more SQL statements that return no rows (e.g. a migration file).
    void exec(std::string_view sql);
    // Prepares exactly one statement; trailing SQL is rejected.
    Statement prepare(std::string_view sql);

    // Current journal mode in lower case, queried with "PRAGMA journal_mode;".
    std::string journal_mode();
    // sqlite3_db_readonly(db, "main") != 0.
    bool is_readonly() const;
    bool in_transaction() const;

    // E§4.4 write permission probe: read-only flag check, BEGIN IMMEDIATE, then
    // ROLLBACK at once with nothing in between. Throws DbError on any failure.
    void probe_writable();

private:
    explicit Database(sqlite3* db) noexcept : db_(db) {}
    void close() noexcept;

    sqlite3* db_ = nullptr;
};

// Write transaction started with BEGIN IMMEDIATE (S§3.1 step 1). Rolls back on
// destruction unless commit() succeeded, so an exception leaves no partial writes.
class WriteTransaction {
public:
    explicit WriteTransaction(Database& db);
    WriteTransaction(const WriteTransaction&) = delete;
    WriteTransaction& operator=(const WriteTransaction&) = delete;
    ~WriteTransaction();

    void commit();
    void rollback();
    bool active() const noexcept { return active_; }

private:
    Database& db_;
    bool active_ = false;
};

}  // namespace inudoge::db
