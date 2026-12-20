#include "parser.h"

namespace inudoge {

Command parse_request(std::string_view input) {
    // The JSON lexer treats a literal NUL as EOF. Do not accept a valid
    // prefix followed by NUL and more input. Escaped JSON NULs remain legal.
    if (input.find('\0') != std::string_view::npos) {
        return {};
    }
    return {nlohmann::json::parse(input.begin(), input.end(), nullptr, false), nullptr};
}

}  // namespace inudoge
