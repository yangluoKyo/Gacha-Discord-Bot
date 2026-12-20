#pragma once

#include <nlohmann/json.hpp>
#include <string_view>

namespace inudoge {

struct Command {
    nlohmann::json raw;     // Original types and presence, including unknown fields.
    nlohmann::json fields;  // Populated by normalize() for object inputs.
};

// Pass the complete input after EOF. Non-objects and parse failures are
// classified by validate() before any field checks (E§6.1).
Command parse_request(std::string_view input);

}  // namespace inudoge
