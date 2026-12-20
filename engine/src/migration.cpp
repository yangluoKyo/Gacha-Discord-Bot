#include "migration.h"

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <exception>
#include <fstream>
#include <iterator>
#include <limits>
#include <map>
#include <set>
#include <system_error>

#include "sha256.h"

namespace inudoge::migration {

namespace fs = std::filesystem;

namespace {

[[noreturn]] void fail(const std::string& message) {
    throw MigrationError(MigrationError::Kind::Migration, message);
}

std::string display(const fs::path& path) {
    const std::u8string u8 = path.filename().u8string();
    return std::string(u8.begin(), u8.end());
}

// "<digits>_<name>.sql" -> version, or 0 when the name does not match.
std::int64_t parse_version(const std::string& name) {
    constexpr std::string_view kSuffix = ".sql";
    if (name.size() <= kSuffix.size() ||
        name.compare(name.size() - kSuffix.size(), kSuffix.size(), kSuffix) != 0) {
        return 0;
    }
    const std::string stem = name.substr(0, name.size() - kSuffix.size());
    std::size_t digits = 0;
    while (digits < stem.size() && stem[digits] >= '0' && stem[digits] <= '9') {
        ++digits;
    }
    if (digits == 0 || digits + 1 >= stem.size() || stem[digits] != '_') {
        return 0;
    }
    std::int64_t version = 0;
    for (std::size_t i = 0; i < digits; ++i) {
        const int digit = stem[i] - '0';
        if (version > (std::numeric_limits<std::int64_t>::max() - digit) / 10) {
            return 0;
        }
        version = version * 10 + digit;
    }
    return version;
}

std::string read_bytes(const fs::path& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        fail("cannot open migration file " + display(path));
    }
    std::string bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (in.bad()) {
        fail("cannot read migration file " + display(path));
    }
    return bytes;
}

struct Pending {
    MigrationFile file;
    std::string sql;
    std::string checksum;
};

void apply_one(db::Database& db, const Pending& pending, const Options& options) {
    const std::int64_t version = pending.file.version;
    const bool rebuild = is_rebuild_migration(pending.sql);
    const std::string applied_at = options.applied_at ? options.applied_at() : utc_now();

    // S§4.4 step 1: outside the transaction, before BEGIN.
    if (rebuild) {
        db.set_foreign_keys(false);
    }

    std::exception_ptr failure;
    try {
        // Step 2. BEGIN IMMEDIATE takes the write lock up front, so a lock wait
        // beyond busy_timeout is reported here as DbError (DB_ERROR, E§2.2).
        db::WriteTransaction transaction(db);
        try {
            // Step 3. Unmarked migrations are refused at DROP TABLE (S§4.4).
            db.exec_script(pending.sql,
                           rebuild ? db::DropTables::Allow : db::DropTables::Refuse);
            if (rebuild && db.foreign_key_violations() > 0) {  // Step 4.
                fail("migration " + std::to_string(version) +
                     " left foreign key violations (PRAGMA foreign_key_check)");
            }
            db::record_schema_migration(db, version, applied_at, pending.checksum);  // Step 5.
            transaction.commit();  // Step 6.
        } catch (const db::DbError& error) {
            // Anything after BEGIN is a failed migration (MIGRATION_ERROR, E§4.5).
            fail("migration " + std::to_string(version) + " failed: " + error.what());
        }
        // Leaving the scope rolls back a transaction that is still open.
    } catch (...) {
        failure = std::current_exception();
    }

    // Step 7: restore and confirm foreign keys whether the version succeeded or not.
    if (rebuild) {
        try {
            db.set_foreign_keys(true);
        } catch (...) {
            if (!failure) {
                throw;
            }
        }
    }
    if (failure) {
        std::rethrow_exception(failure);
    }
}

}  // namespace

MigrationError::MigrationError(Kind kind, const std::string& message)
    : std::runtime_error(message), kind_(kind) {}

bool is_rebuild_migration(std::string_view sql) {
    return sql.substr(0, sql.find('\n')) == kRebuildMarker;
}

std::string utc_now() {
    using namespace std::chrono;
    const auto now = floor<seconds>(system_clock::now());
    const auto day = floor<days>(now);
    const year_month_day ymd{day};
    const hh_mm_ss<seconds> time{now - day};
    char buffer[32];
    std::snprintf(buffer, sizeof buffer, "%04d-%02u-%02uT%02d:%02d:%02dZ", int(ymd.year()),
                  unsigned(ymd.month()), unsigned(ymd.day()), int(time.hours().count()),
                  int(time.minutes().count()), int(time.seconds().count()));
    return buffer;
}

std::vector<MigrationFile> scan_directory(const fs::path& dir) {
    std::error_code ec;
    if (!fs::is_directory(dir, ec)) {
        fail("migration directory is missing or not a directory");
    }
    std::vector<MigrationFile> files;
    fs::directory_iterator it(dir, ec);
    if (ec) {
        fail("migration directory is not readable: " + ec.message());
    }
    for (; it != fs::directory_iterator(); it.increment(ec)) {
        if (ec) {
            fail("migration directory is not readable: " + ec.message());
        }
        const fs::path& path = it->path();
        const std::u8string u8 = path.filename().u8string();
        const std::string name(u8.begin(), u8.end());
        if (name.size() < 4 || name.compare(name.size() - 4, 4, ".sql") != 0) {
            continue;  // e.g. .gitkeep
        }
        const std::int64_t version = parse_version(name);
        if (version == 0) {
            fail("migration file name has no valid version: " + name);
        }
        if (!fs::is_regular_file(path, ec)) {
            fail("migration entry is not a regular file: " + name);
        }
        files.push_back({version, path});
    }
    if (ec) {
        fail("migration directory is not readable: " + ec.message());
    }
    std::sort(files.begin(), files.end(),
              [](const MigrationFile& a, const MigrationFile& b) { return a.version < b.version; });
    for (std::size_t i = 1; i < files.size(); ++i) {
        if (files[i].version == files[i - 1].version) {
            fail("two migration files share version " + std::to_string(files[i].version));
        }
    }
    return files;
}

Result run(db::Database& db, const fs::path& migration_dir, std::int64_t expected_version,
           const Options& options) {
    // S§4.3 step 2.
    db::ensure_schema_migrations(db);
    const std::vector<MigrationFile> files = scan_directory(migration_dir);
    const std::vector<db::AppliedMigration> applied = db::applied_migrations(db);
    const std::int64_t current = db::schema_version(db);

    // Step 3: compare with the compiled-in target, never with the newest file (E§6.6).
    if (current > expected_version) {
        throw MigrationError(MigrationError::Kind::SchemaTooNew,
                             "database version " + std::to_string(current) +
                                 " is newer than target " + std::to_string(expected_version));
    }

    std::map<std::int64_t, const MigrationFile*> by_version;
    for (const MigrationFile& file : files) {
        by_version[file.version] = &file;
    }

    // Step 4a: every applied version keeps its file and its exact checksum.
    std::set<std::int64_t> applied_versions;
    for (const db::AppliedMigration& record : applied) {
        applied_versions.insert(record.version);
        const auto found = by_version.find(record.version);
        if (found == by_version.end()) {
            fail("file of applied migration " + std::to_string(record.version) + " is missing");
        }
        const std::string checksum = sha256::hex_digest(read_bytes(found->second->path));
        if (checksum != record.checksum) {
            fail("checksum of applied migration " + std::to_string(record.version) +
                 " does not match");
        }
    }

    // Step 4b: every pending file has no UTF-8 BOM and no CR byte. The bytes read
    // here are the ones executed and checksummed, so both always agree.
    std::vector<Pending> to_apply;
    for (const MigrationFile& file : files) {
        if (applied_versions.count(file.version) != 0) {
            continue;
        }
        std::string sql = read_bytes(file.path);
        if (sql.size() >= 3 && sql.compare(0, 3, "\xEF\xBB\xBF") == 0) {
            fail("pending migration " + display(file.path) + " starts with a UTF-8 BOM");
        }
        if (sql.find('\r') != std::string::npos) {
            fail("pending migration " + display(file.path) + " contains a CR byte");
        }
        if (file.version > expected_version) {
            continue;  // Beyond the target of this engine build.
        }
        if (file.version < current) {
            fail("pending migration " + std::to_string(file.version) +
                 " is older than database version " + std::to_string(current));
        }
        std::string checksum = sha256::hex_digest(sql);
        to_apply.push_back({file, std::move(sql), std::move(checksum)});
    }

    const std::int64_t reachable = to_apply.empty() ? current : to_apply.back().file.version;
    if (reachable != expected_version) {
        fail("migration files do not reach target version " + std::to_string(expected_version));
    }

    // Step 5: ascending order, one transaction per version; stop at the first failure.
    Result result;
    for (const Pending& pending : to_apply) {
        apply_one(db, pending, options);
        ++result.applied_count;
    }

    // Step 6.
    result.schema_version = db::schema_version(db);
    if (result.schema_version != expected_version) {
        fail("database version " + std::to_string(result.schema_version) +
             " differs from target " + std::to_string(expected_version) + " after migration");
    }
    return result;
}

Result run(const fs::path& db_path, const fs::path& migration_dir, std::int64_t expected_version,
           const Options& options) {
    db::Database db = db::Database::open(db_path, db::OpenMode::CreateIfMissing);  // Step 1.
    return run(db, migration_dir, expected_version, options);
}

}  // namespace inudoge::migration
