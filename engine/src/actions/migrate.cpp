#include "actions.h"
#include "db.h"
#include "errors.h"
#include "migration.h"
#include "paths.h"

namespace inudoge::actions {

nlohmann::json migrate(const Command&) {
    const auto database = database_path();
    if (!database.error.empty()) {
        return failure(database.error);
    }
    const auto directory = migration_directory();
    if (!directory.error.empty()) {
        return failure(directory.error);
    }

    try {
#ifdef INUDOGE_TEST_MIGRATION_TARGET
        constexpr auto target = INUDOGE_TEST_MIGRATION_TARGET;
#else
        constexpr auto target = db::EXPECTED_SCHEMA_VERSION;
#endif
        const auto result = migration::run(database.path, directory.path, target);
        return {{"ok", true}, {"schema_version", result.schema_version},
                {"applied_count", result.applied_count}};
    } catch (const migration::MigrationError& error) {
        return failure(error.kind() == migration::MigrationError::Kind::SchemaTooNew
                           ? "SCHEMA_TOO_NEW"
                           : "MIGRATION_ERROR");
    } catch (const db::DbError&) {
        return failure("DB_ERROR");
    }
}

}  // namespace inudoge::actions
