#pragma once

// E§5.12, S§4.1–4.5: migration orchestration. Scans MIGRATION_DIR, checks the
// target version, applied files and checksums, then applies pending versions in
// ascending order, each in its own transaction. All SQLite access goes through
// db.h (E§5.6); actions/migrate.cpp only maps requests and responses (E§4.5).

#include <cstdint>
#include <filesystem>
#include <functional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

#include "db.h"

namespace inudoge::migration {

// Consistency failures that are not plain database errors. Database open, lock
// wait and transaction failures surface as db::DbError (DB_ERROR) instead.
class MigrationError : public std::runtime_error {
public:
    enum class Kind {
        // The database version is above the target version (S§4.3 step 3).
        SchemaTooNew,
        // Directory unreadable, applied file missing, checksum mismatch, BOM or CR
        // in a pending file, or a migration that failed to execute (E§4.5).
        Migration,
    };

    MigrationError(Kind kind, const std::string& message);
    Kind kind() const noexcept { return kind_; }

private:
    Kind kind_;
};

// One file of MIGRATION_DIR named "<digits>_<name>.sql" (S§4.2).
struct MigrationFile {
    std::int64_t version = 0;
    std::filesystem::path path;
};

struct Result {
    // Final applied version, read back from schema_migrations (S§4.3 step 6).
    std::int64_t schema_version = 0;
    // Versions applied by this run only; 0 when nothing was pending (E§4.5).
    int applied_count = 0;
};

struct Options {
    // UTC event timestamp such as 2026-08-16T02:15:31Z for applied_at (S§6.3).
    std::function<std::string()> applied_at = nullptr;
};

// S§4.2: the exact first line of a migration that rebuilds or drops tables.
inline constexpr std::string_view kRebuildMarker = "-- inudoge:rebuild-tables";

// True only when the bytes up to the first LF (or the whole file without one)
// equal kRebuildMarker. Such a migration runs with foreign keys switched off
// outside its transaction and may drop tables (S§4.4 steps 1, 4 and 7); any
// other migration that drops a table fails with MIGRATION_ERROR.
bool is_rebuild_migration(std::string_view sql);

// Current UTC time in the S§6.3 timestamp format.
std::string utc_now();

// Lists the migration files of a directory in ascending version order. Files
// that do not end in ".sql" are ignored. Throws MigrationError (Migration) when
// the directory is missing or unreadable, a ".sql" name has no valid version,
// or two files share a version.
std::vector<MigrationFile> scan_directory(const std::filesystem::path& dir);

// S§4.3 steps 2–6 on an already opened connection.
Result run(db::Database& db, const std::filesystem::path& migration_dir,
           std::int64_t expected_version, const Options& options = {});

// S§4.3 step 1: opens db_path with OpenMode::CreateIfMissing (migrate only,
// E§5.6), then runs the steps above.
Result run(const std::filesystem::path& db_path, const std::filesystem::path& migration_dir,
           std::int64_t expected_version, const Options& options = {});

}  // namespace inudoge::migration
