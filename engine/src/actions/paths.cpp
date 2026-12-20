#include "paths.h"

#include "db.h"

#include <cstdlib>
#include <system_error>

namespace inudoge::actions {
namespace {

namespace fs = std::filesystem;

fs::path configured_path(const char* name) {
    const char* value = std::getenv(name);
    return value ? fs::path(value) : fs::path{};
}

PathCheck directory(const char* name, std::string_view unavailable) {
    const auto path = configured_path(name);
    if (!path.is_absolute()) {
        return {path, "CONFIG_ERROR"};
    }
    std::error_code ec;
    const auto status = fs::status(path, ec);
    if ((!ec && !fs::is_directory(status)) || ec == std::errc::not_a_directory) {
        return {path, "CONFIG_ERROR"};
    }
    // Opening the directory checks read access. Looking up "." also needs search access.
    if (ec || !fs::is_directory(path / ".", ec)) {
        return {path, unavailable};
    }
    const fs::directory_iterator probe(path, ec);
    return {path, ec ? unavailable : std::string_view{}};
}

}  // namespace

PathCheck database_path() {
    const auto path = configured_path("DB_PATH");
    if (!path.is_absolute() || !path.has_filename()) {
        return {path, "CONFIG_ERROR"};
    }
    std::error_code ec;
    const auto status = fs::status(path, ec);
    if ((!ec && !fs::is_regular_file(status)) || ec == std::errc::not_a_directory) {
        return {path, "CONFIG_ERROR"};
    }
    // Missing files are valid paths. Only the database open mode decides creation.
    if (ec && ec != std::errc::no_such_file_or_directory) {
        return {path, "DB_ERROR"};
    }
    return {path, {}};
}

PathCheck data_directory() {
    return directory("DATA_DIR", "CONFIG_ERROR");
}

PathCheck migration_directory() {
    return directory("MIGRATION_DIR", "MIGRATION_ERROR");
}

std::string_view check_player_schema(db::Database& connection) {
    const auto version = db::schema_version(connection);
    if (version < db::EXPECTED_SCHEMA_VERSION) {
        return "SCHEMA_OUTDATED";
    }
    if (version > db::EXPECTED_SCHEMA_VERSION) {
        return "SCHEMA_TOO_NEW";
    }
    return {};
}

std::string_view check_player_paths() {
    const auto database = database_path();
    if (!database.error.empty()) {
        return database.error;
    }
    const auto data = data_directory();
    if (!data.error.empty()) {
        return data.error;
    }
    try {
        auto connection = db::Database::open(database.path, db::OpenMode::ExistingOnly);
        return check_player_schema(connection);
    } catch (const db::DbError&) {
        return "DB_ERROR";
    }
}

}  // namespace inudoge::actions
