#pragma once

// E§5.6, S§2.6: the only gateway to SQLite. Operation modules and migration.cpp
// use this header and never call the SQLite C API directly, so it deliberately
// does not include <sqlite3.h>.

#include <cstdint>
#include <filesystem>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

struct sqlite3;
struct sqlite3_stmt;

namespace inudoge {
struct Card;
struct GameTime;
}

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
// E§6.6: the engine targets 001_initial.sql regardless of files in MIGRATION_DIR.
inline constexpr std::int64_t EXPECTED_SCHEMA_VERSION = 1;

class Database;

// Whether a migration script may drop tables (S§4.4). Only migrations carrying
// the S§4.2 rebuild marker run with Allow; any other script is refused at the
// first DROP TABLE so cascading foreign keys cannot silently empty child tables.
enum class DropTables { Refuse, Allow };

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
    // Executes a migration file's SQL (S§4.4 step 3) inside a transaction the caller
    // already opened. Transaction control statements (BEGIN, COMMIT, END, ROLLBACK)
    // are refused by an authorizer so the file cannot end that transaction, and so
    // is DROP TABLE unless drop_tables is Allow; NUL bytes are refused because
    // SQLite would silently stop reading at them.
    void exec_script(std::string_view sql, DropTables drop_tables);
    // Prepares exactly one statement; trailing SQL is rejected.
    Statement prepare(std::string_view sql);

    // Current journal mode in lower case, queried with "PRAGMA journal_mode;".
    std::string journal_mode();
    // sqlite3_db_readonly(db, "main") != 0.
    bool is_readonly() const;
    bool in_transaction() const;

    // S§4.4 steps 1 and 7: "PRAGMA foreign_keys = ON/OFF;" outside a transaction,
    // read back and confirmed. Throws DbError inside a transaction or on mismatch.
    void set_foreign_keys(bool enabled);
    bool foreign_keys_enabled();
    // S§4.4 step 4: number of rows returned by "PRAGMA foreign_key_check;".
    std::int64_t foreign_key_violations();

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

// ---- draw (S§3.1–3.2) -----------------------------------------------------

struct DrawPlayer {
    std::string user_id;
    std::int64_t total_draws;
    std::int64_t non_ur_streak;
    std::optional<std::string> last_draw_day;
};

struct DrawUpdate {
    std::int64_t total_draws;
    std::int64_t non_ur_streak;
    bool is_new;
};

// The caller owns one WriteTransaction from before reading GameTime through
// commit or rollback. Only draw may create a missing player.
DrawPlayer load_draw_player(Database& db, std::string_view user_id, const GameTime& time);
// Called when last_draw_day matches. Missing history is a database error.
std::string daily_card_id(Database& db, std::string_view user_id, std::string_view draw_day);
DrawUpdate record_draw(Database& db, const DrawPlayer& before, const GameTime& time,
                       const Card& card, int ur_rate_bp);
// Accept the exact result type of ur_rate_bp(), never an implicit narrowing
// conversion (including floating point or bool) before validation.
template <typename T>
DrawUpdate record_draw(Database&, const DrawPlayer&, const GameTime&, const Card&, T) = delete;

// ---- schema_migrations (S§4.1, E§5.6, E§6.6) ------------------------------

struct AppliedMigration {
    std::int64_t version = 0;
    // The stored checksum, or an empty string when the stored value is not TEXT,
    // so that a malformed record never matches (S§4.3).
    std::string checksum;
};

// migrate only: CREATE TABLE IF NOT EXISTS schema_migrations (S§4.1).
void ensure_schema_migrations(Database& db);
// Highest applied version; 0 when the table is missing or empty. Never creates
// the table, so business operations and health may call it (E§6.6).
std::int64_t schema_version(Database& db);
// All applied versions in ascending order. The table must exist.
std::vector<AppliedMigration> applied_migrations(Database& db);
// S§4.4 step 5: INSERT INTO schema_migrations (version, applied_at, checksum).
void record_schema_migration(Database& db, std::int64_t version, std::string_view applied_at,
                             std::string_view checksum);

}  // namespace inudoge::db
