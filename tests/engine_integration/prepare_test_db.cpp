// Test builds only. Use the real migration implementation until TASK-0406.
#include "migration.h"

#include <cstdio>
#include <cstdlib>

int main() {
    const char* database = std::getenv("DB_PATH");
    const char* migrations = std::getenv("MIGRATION_DIR");
    if (!database || !migrations) {
        return EXIT_FAILURE;
    }
    try {
        const auto result = inudoge::migration::run(
            database, migrations, inudoge::db::EXPECTED_SCHEMA_VERSION);
        return result.schema_version == inudoge::db::EXPECTED_SCHEMA_VERSION
                   ? EXIT_SUCCESS : EXIT_FAILURE;
    } catch (...) {
        std::fputs("Could not migrate temporary test database.\n", stderr);
        return EXIT_FAILURE;
    }
}
