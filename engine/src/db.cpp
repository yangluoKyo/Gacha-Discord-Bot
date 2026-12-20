#include "db.h"

#include <sqlite3.h>

#include <cctype>
#include <utility>

namespace inudoge::db {

namespace {

int primary_code(int rc) noexcept { return rc & 0xff; }

[[noreturn]] void fail(sqlite3* db, int rc, std::string_view context) {
    std::string message(context);
    message += ": ";
    message += db != nullptr ? sqlite3_errmsg(db) : sqlite3_errstr(rc);
    throw DbError(primary_code(rc), message);
}

std::string to_utf8(const std::filesystem::path& path) {
    const std::u8string u8 = path.u8string();
    return std::string(u8.begin(), u8.end());
}

bool only_whitespace(const char* begin, const char* end) {
    for (const char* p = begin; p != end; ++p) {
        if (!std::isspace(static_cast<unsigned char>(*p))) {
            return false;
        }
    }
    return true;
}

std::string lower_ascii(std::string value) {
    for (char& c : value) {
        c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    }
    return value;
}

}  // namespace

DbError::DbError(int sqlite_code, const std::string& message)
    : std::runtime_error(message), sqlite_code_(sqlite_code) {}

// ---- Statement --------------------------------------------------------------

Statement::Statement(Statement&& other) noexcept
    : db_(std::exchange(other.db_, nullptr)), stmt_(std::exchange(other.stmt_, nullptr)) {}

Statement& Statement::operator=(Statement&& other) noexcept {
    if (this != &other) {
        sqlite3_finalize(stmt_);
        db_ = std::exchange(other.db_, nullptr);
        stmt_ = std::exchange(other.stmt_, nullptr);
    }
    return *this;
}

Statement::~Statement() { sqlite3_finalize(stmt_); }

void Statement::check_bind(int rc, int index) {
    if (rc != SQLITE_OK) {
        fail(db_, rc, "bind parameter " + std::to_string(index));
    }
}

Statement& Statement::bind(int index, std::int64_t value) {
    check_bind(sqlite3_bind_int64(stmt_, index, static_cast<sqlite3_int64>(value)), index);
    return *this;
}

Statement& Statement::bind(int index, std::string_view value) {
    check_bind(sqlite3_bind_text64(stmt_, index, value.data(), value.size(), SQLITE_TRANSIENT,
                                   SQLITE_UTF8),
               index);
    return *this;
}

Statement& Statement::bind_null(int index) {
    check_bind(sqlite3_bind_null(stmt_, index), index);
    return *this;
}

bool Statement::step() {
    const int rc = sqlite3_step(stmt_);
    if (rc == SQLITE_ROW) {
        return true;
    }
    if (rc == SQLITE_DONE) {
        return false;
    }
    fail(db_, rc, "step");
}

void Statement::run() {
    if (step()) {
        throw DbError(SQLITE_MISUSE, "run: statement returned a row");
    }
}

void Statement::reset() {
    sqlite3_reset(stmt_);
    sqlite3_clear_bindings(stmt_);
}

int Statement::column_count() const { return sqlite3_column_count(stmt_); }

bool Statement::column_is_null(int column) const {
    return sqlite3_column_type(stmt_, column) == SQLITE_NULL;
}

std::int64_t Statement::column_int64(int column) const {
    if (sqlite3_column_type(stmt_, column) != SQLITE_INTEGER) {
        throw DbError(SQLITE_MISMATCH, "column " + std::to_string(column) + " is not INTEGER");
    }
    return static_cast<std::int64_t>(sqlite3_column_int64(stmt_, column));
}

std::string Statement::column_text(int column) const {
    if (sqlite3_column_type(stmt_, column) != SQLITE_TEXT) {
        throw DbError(SQLITE_MISMATCH, "column " + std::to_string(column) + " is not TEXT");
    }
    const auto* text = reinterpret_cast<const char*>(sqlite3_column_text(stmt_, column));
    const int bytes = sqlite3_column_bytes(stmt_, column);
    return std::string(text, static_cast<std::size_t>(bytes));
}

// ---- Database ---------------------------------------------------------------

Database Database::open(const std::filesystem::path& path, OpenMode mode) {
    if (path.empty()) {
        // An empty name would make SQLite open a private temporary database.
        throw DbError(SQLITE_CANTOPEN, "open: empty database path");
    }

    int flags = SQLITE_OPEN_READWRITE;
    if (mode == OpenMode::CreateIfMissing) {
        flags |= SQLITE_OPEN_CREATE;  // E§5.6: migrate only.
    }

    sqlite3* handle = nullptr;
    const std::string name = to_utf8(path);
    const int rc = sqlite3_open_v2(name.c_str(), &handle, flags, nullptr);
    if (rc != SQLITE_OK) {
        const std::string message =
            std::string("open: ") + (handle != nullptr ? sqlite3_errmsg(handle) : sqlite3_errstr(rc));
        sqlite3_close_v2(handle);
        throw DbError(primary_code(rc), message);
    }

    Database db(handle);

    // S§2.6: every connection.
    db.exec("PRAGMA foreign_keys = ON;");
    db.exec("PRAGMA busy_timeout = 5000;");
    {
        Statement check = db.prepare("PRAGMA foreign_keys;");
        if (!check.step() || check.column_int64(0) != 1) {
            throw DbError(SQLITE_ERROR, "open: foreign_keys could not be enabled");
        }
    }
    {
        Statement check = db.prepare("PRAGMA busy_timeout;");
        if (!check.step() || check.column_int64(0) != kBusyTimeoutMs) {
            throw DbError(SQLITE_ERROR, "open: busy_timeout could not be set");
        }
    }

    // S§2.6: initialisation and business connections enable WAL and confirm it;
    // health only queries the mode (E§4.4), which the caller does via journal_mode().
    if (mode != OpenMode::ExistingCheckOnly) {
        Statement wal = db.prepare("PRAGMA journal_mode = WAL;");
        if (!wal.step() || wal.column_is_null(0) || lower_ascii(wal.column_text(0)) != "wal") {
            throw DbError(SQLITE_ERROR, "open: journal_mode could not be set to wal");
        }
    }

    return db;
}

Database::Database(Database&& other) noexcept : db_(std::exchange(other.db_, nullptr)) {}

Database& Database::operator=(Database&& other) noexcept {
    if (this != &other) {
        close();
        db_ = std::exchange(other.db_, nullptr);
    }
    return *this;
}

Database::~Database() { close(); }

void Database::close() noexcept {
    if (db_ != nullptr) {
        sqlite3_close_v2(db_);
        db_ = nullptr;
    }
}

void Database::exec(std::string_view sql) {
    const std::string text(sql);
    char* error = nullptr;
    const int rc = sqlite3_exec(db_, text.c_str(), nullptr, nullptr, &error);
    if (rc != SQLITE_OK) {
        std::string message = "exec: ";
        message += error != nullptr ? error : sqlite3_errstr(rc);
        sqlite3_free(error);
        throw DbError(primary_code(rc), message);
    }
}

namespace {

int authorize_script(void* drop_tables, int action, const char*, const char*, const char*,
                     const char*) {
    if (action == SQLITE_TRANSACTION) {
        return SQLITE_DENY;
    }
    if ((action == SQLITE_DROP_TABLE || action == SQLITE_DROP_TEMP_TABLE) &&
        *static_cast<const DropTables*>(drop_tables) != DropTables::Allow) {
        return SQLITE_DENY;  // S§4.4: only marked rebuild migrations may drop tables.
    }
    return SQLITE_OK;
}

}  // namespace

void Database::exec_script(std::string_view sql, DropTables drop_tables) {
    if (sql.find('\0') != std::string_view::npos) {
        throw DbError(SQLITE_MISUSE, "exec_script: SQL contains a NUL byte");
    }
    sqlite3_set_authorizer(db_, authorize_script, &drop_tables);
    try {
        exec(sql);
    } catch (...) {
        sqlite3_set_authorizer(db_, nullptr, nullptr);
        throw;
    }
    sqlite3_set_authorizer(db_, nullptr, nullptr);
}

Statement Database::prepare(std::string_view sql) {
    sqlite3_stmt* stmt = nullptr;
    const char* tail = nullptr;
    const int rc = sqlite3_prepare_v2(db_, sql.data(), static_cast<int>(sql.size()), &stmt, &tail);
    if (rc != SQLITE_OK) {
        fail(db_, rc, "prepare");
    }
    Statement statement(db_, stmt);
    if (stmt == nullptr) {
        throw DbError(SQLITE_MISUSE, "prepare: no SQL statement");
    }
    if (!only_whitespace(tail, sql.data() + sql.size())) {
        throw DbError(SQLITE_MISUSE, "prepare: more than one SQL statement");
    }
    return statement;
}

std::string Database::journal_mode() {
    Statement query = prepare("PRAGMA journal_mode;");
    if (!query.step()) {
        throw DbError(SQLITE_ERROR, "journal_mode: no result");
    }
    return lower_ascii(query.column_text(0));
}

bool Database::is_readonly() const { return sqlite3_db_readonly(db_, "main") != 0; }

bool Database::in_transaction() const { return sqlite3_get_autocommit(db_) == 0; }

void Database::set_foreign_keys(bool enabled) {
    if (in_transaction()) {
        // S§4.4: switching foreign_keys inside a transaction has no effect.
        throw DbError(SQLITE_MISUSE, "set_foreign_keys: inside a transaction");
    }
    exec(enabled ? "PRAGMA foreign_keys = ON;" : "PRAGMA foreign_keys = OFF;");
    if (foreign_keys_enabled() != enabled) {
        throw DbError(SQLITE_ERROR, "set_foreign_keys: setting did not take effect");
    }
}

bool Database::foreign_keys_enabled() {
    Statement query = prepare("PRAGMA foreign_keys;");
    if (!query.step()) {
        throw DbError(SQLITE_ERROR, "foreign_keys: no result");
    }
    return query.column_int64(0) != 0;
}

std::int64_t Database::foreign_key_violations() {
    Statement query = prepare("PRAGMA foreign_key_check;");
    std::int64_t rows = 0;
    while (query.step()) {
        ++rows;
    }
    return rows;
}

void Database::probe_writable() {
    if (is_readonly()) {
        throw DbError(SQLITE_READONLY, "probe: database connection is read-only");
    }
    exec("BEGIN IMMEDIATE;");
    exec("ROLLBACK;");
}

// ---- WriteTransaction -------------------------------------------------------

WriteTransaction::WriteTransaction(Database& db) : db_(db) {
    db_.exec("BEGIN IMMEDIATE;");
    active_ = true;
}

WriteTransaction::~WriteTransaction() {
    if (active_) {
        try {
            rollback();
        } catch (...) {
            // Closing the connection discards the open transaction anyway.
        }
    }
}

void WriteTransaction::commit() {
    if (!active_) {
        throw DbError(SQLITE_MISUSE, "commit: transaction is not active");
    }
    try {
        db_.exec("COMMIT;");
    } catch (...) {
        // Some failures roll back automatically; keep active_ only if still open.
        active_ = db_.in_transaction();
        throw;
    }
    active_ = false;
}

void WriteTransaction::rollback() {
    if (!active_) {
        return;
    }
    active_ = false;
    if (db_.in_transaction()) {
        db_.exec("ROLLBACK;");
    }
}

// ---- schema_migrations ------------------------------------------------------

void ensure_schema_migrations(Database& db) {
    db.exec(
        "CREATE TABLE IF NOT EXISTS schema_migrations (\n"
        "    version     INTEGER PRIMARY KEY,\n"
        "    applied_at  TEXT NOT NULL,\n"
        "    checksum    TEXT NOT NULL\n"
        ");");
}

std::int64_t schema_version(Database& db) {
    Statement exists = db.prepare(
        "SELECT count(*) FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations';");
    if (!exists.step() || exists.column_int64(0) == 0) {
        return 0;
    }
    Statement query = db.prepare("SELECT max(version) FROM schema_migrations;");
    if (!query.step() || query.column_is_null(0)) {
        return 0;
    }
    return query.column_int64(0);
}

std::vector<AppliedMigration> applied_migrations(Database& db) {
    Statement query = db.prepare(
        "SELECT version, CASE WHEN typeof(checksum) = 'text' THEN checksum ELSE '' END "
        "FROM schema_migrations ORDER BY version;");
    std::vector<AppliedMigration> rows;
    while (query.step()) {
        rows.push_back({query.column_int64(0), query.column_text(1)});
    }
    return rows;
}

void record_schema_migration(Database& db, std::int64_t version, std::string_view applied_at,
                             std::string_view checksum) {
    Statement insert = db.prepare(
        "INSERT INTO schema_migrations (version, applied_at, checksum) "
        "VALUES (:version, :applied_at, :checksum);");
    insert.bind(1, version).bind(2, applied_at).bind(3, checksum).run();
}

}  // namespace inudoge::db
