#pragma once

#include "parser.h"

namespace inudoge::actions {

// Called only after validation. The process entry adds protocol_version and action.
nlohmann::json draw(const Command& command);
nlohmann::json profile(const Command& command);
nlohmann::json inventory(const Command& command);
nlohmann::json health(const Command& command);
nlohmann::json migrate(const Command& command);

}  // namespace inudoge::actions
