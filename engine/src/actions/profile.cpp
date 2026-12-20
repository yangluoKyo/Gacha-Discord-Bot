#include "actions.h"
#include "errors.h"
#include "paths.h"

#include <stdexcept>

namespace inudoge::actions {

nlohmann::json profile(const Command&) {
    if (const auto error = check_player_paths(); !error.empty()) {
        return failure(error);
    }
    throw std::logic_error("profile pending TASK-0401");
}

}  // namespace inudoge::actions
