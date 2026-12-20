#include "actions.h"
#include "errors.h"
#include "paths.h"

#include <stdexcept>

namespace inudoge::actions {

nlohmann::json draw(const Command&) {
    if (const auto error = check_player_paths(); !error.empty()) {
        return failure(error);
    }
    throw std::logic_error("draw pending TASK-0308");
}

}  // namespace inudoge::actions
