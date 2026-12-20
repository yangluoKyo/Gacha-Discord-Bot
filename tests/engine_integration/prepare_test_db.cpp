// Test builds only. Use the real migration implementation until TASK-0406.
#include "migration.h"

#include <cstdio>
#include <cstdlib>
#include <string_view>

int main(int argc, char** argv) {
    auto target = inudoge::db::EXPECTED_SCHEMA_VERSION;
    // Exercise newer databases with an actual additional migration in the fixture.
    if (argc == 2 && std::string_view(argv[1]) == "--next-version") {
        ++target;
    } else if (argc != 1) {
        return EXIT_FAILURE;
    }
    const char* database = std::getenv("DB_PATH");
    const char* migrations = std::getenv("MIGRATION_DIR");
    if (!database || !migrations) {
        return EXIT_FAILURE;
    }
    try {
        const auto result = inudoge::migration::run(database, migrations, target);
        return result.schema_version == target ? EXIT_SUCCESS : EXIT_FAILURE;
    } catch (...) {
        std::fputs("Could not migrate temporary test database.\n", stderr);
        return EXIT_FAILURE;
    }
}
