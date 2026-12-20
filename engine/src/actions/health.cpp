#include "actions.h"
#include "db.h"
#include "errors.h"
#include "paths.h"
#include "pool.h"

namespace inudoge::actions {

nlohmann::json health(const Command&) {
    // Path failures belong to individual checks. Keep independent checks running.
    nlohmann::json checks = {
        {"database", "skipped"}, {"schema", "skipped"}, {"migration_dir", "skipped"},
        {"settings", "skipped"}, {"pool", "skipped"}, {"cards", "skipped"},
        {"card_refs", "skipped"}, {"active_pool", "skipped"},
    };
    nlohmann::json version = nullptr;
    const auto database = database_path();
    if (!database.error.empty()) {
        checks["database"] = database.error;
    } else {
        try {
            auto connection = db::Database::open(database.path, db::OpenMode::ExistingCheckOnly);
            const auto current = db::schema_version(connection);
            version = current;
            if (current < db::EXPECTED_SCHEMA_VERSION) {
                checks["schema"] = "SCHEMA_OUTDATED";
            } else if (current > db::EXPECTED_SCHEMA_VERSION) {
                checks["schema"] = "SCHEMA_TOO_NEW";
            } else {
                checks["schema"] = "ok";
            }
            connection.probe_writable();
            checks["database"] = connection.journal_mode() == "wal" ? "ok" : "DB_ERROR";
        } catch (const db::DbError&) {
            checks["database"] = "DB_ERROR";
        }
    }
    const auto migrations = migration_directory();
    checks["migration_dir"] = migrations.error.empty() ? "ok" : migrations.error;

    const auto data = data_directory();
    if (!data.error.empty()) {
        checks["settings"] = data.error;
    } else {
        try {
            load_settings(data.path);
            checks["settings"] = "ok";
        } catch (const SettingsError&) {
            checks["settings"] = "CONFIG_ERROR";
        }
        // TASK-0403/0404 will connect the content checks. Never report false success.
        checks["pool"] = "INTERNAL_ERROR";
        checks["cards"] = "INTERNAL_ERROR";
    }

    for (const auto key : {"database", "schema", "migration_dir", "settings", "pool",
                           "cards", "card_refs", "active_pool"}) {
        const auto& status = checks.at(key).get_ref<const std::string&>();
        if (status != "ok" && status != "skipped") {
            auto result = failure(status);
            result["checks"] = checks;
            result["schema_version"] = version;
            return result;
        }
    }
    return {{"ok", true}, {"checks", checks}, {"schema_version", version}};
}

}  // namespace inudoge::actions
