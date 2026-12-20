#pragma once

#include "parser.h"

#include <optional>
#include <string_view>

namespace inudoge {

// After normalize(), return the first E§6.1 error code, or nullopt on success.
std::optional<std::string_view> validate(const Command& command);

}  // namespace inudoge
