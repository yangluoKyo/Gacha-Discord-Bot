// TASK-0202 AC7: db.h is the only database interface for operation modules and
// migration.cpp (E§5.6). Including it must not pull in the SQLite C API.

#include <doctest/doctest.h>

#include "db.h"

#if defined(SQLITE_VERSION) || defined(SQLITE_OK)
#error "db.h must not expose <sqlite3.h> to its users"
#endif

TEST_CASE("AC7 db.h does not expose the SQLite C API (E§5.6)") {
    // Compiling this file is the check; the opaque handles are only declared.
    CHECK(sizeof(inudoge::db::Database) == sizeof(void*));
}
