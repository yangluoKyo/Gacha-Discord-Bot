#include "actions.h"
#include "errors.h"
#include "paths.h"

#include <stdexcept>

namespace inudoge::actions {

nlohmann::json inventory(const Command&) {
    if (const auto error = check_player_paths(); !error.empty()) {
        return failure(error);
    }
    throw std::logic_error("inventory pending TASK-0402");
}

}  // namespace inudoge::actions
