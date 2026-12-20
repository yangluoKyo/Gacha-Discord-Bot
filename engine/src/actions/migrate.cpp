#include "actions.h"
#include "errors.h"
#include "paths.h"

#include <stdexcept>

namespace inudoge::actions {

nlohmann::json migrate(const Command&) {
    if (const auto database = database_path(); !database.error.empty()) {
        return failure(database.error);
    }
    if (const auto directory = migration_directory(); !directory.error.empty()) {
        return failure(directory.error);
    }
    // No database creation before the formal migration action is connected.
    throw std::logic_error("migrate pending TASK-0406");
}

}  // namespace inudoge::actions
