#include "actions.h"
#include "errors.h"
#include "normalize.h"
#include "parser.h"
#include "validator.h"

#include <cstdio>
#include <cstdlib>
#include <string>
#include <string_view>

namespace {

using namespace inudoge;
using Json = nlohmann::json;

struct Action {
    std::string_view name;
    Json (*run)(const Command&);
};

const Action* recognize(const Command& command) {
    static constexpr Action actions_by_name[] = {
        {"draw", actions::draw}, {"profile", actions::profile},
        {"inventory", actions::inventory}, {"health", actions::health},
        {"migrate", actions::migrate},
    };
    const auto it = command.raw.find("action");
    if (it != command.raw.end() && it->is_string()) {
        for (const auto& action : actions_by_name) {
            if (it->get_ref<const std::string&>() == action.name) {
                return &action;
            }
        }
    }
    return nullptr;
}

std::string response(const Action* action, Json result) {
    result["protocol_version"] = 1;
    result["action"] = action ? Json(action->name) : Json(nullptr);
    return result.dump() + '\n';
}

std::string handle(const std::string& input) {
    const Action* action = nullptr;
    try {
        auto command = parse_request(input);
        // Echo known names even on version errors, without dispatching early.
        action = recognize(command);
        normalize(command);
        if (const auto error = validate(command)) {
            return response(action, failure(*error));
        }
        if (!action) {
            return response(nullptr, failure("INVALID_ACTION"));
        }
        return response(action, action->run(command));
    } catch (...) {
        std::fputs("inudoge-engine: internal error\n", stderr);
        return response(action, failure("INTERNAL_ERROR"));
    }
}

}  // namespace

int main() {
    try {
        std::string input;
        char buffer[8192];
        while (const auto count = std::fread(buffer, 1, sizeof buffer, stdin)) {
            input.append(buffer, count);
        }
        if (std::ferror(stdin) || !std::feof(stdin)) {
            std::fputs("inudoge-engine: input failed\n", stderr);
            return EXIT_FAILURE;
        }

        // Finish serialization before writing. Never retry with a second response.
        const auto output = handle(input);
        if (std::fwrite(output.data(), 1, output.size(), stdout) != output.size() ||
            std::fflush(stdout) != 0) {
            std::fputs("inudoge-engine: output failed\n", stderr);
            return EXIT_FAILURE;
        }
        return EXIT_SUCCESS;
    } catch (...) {
        std::fputs("inudoge-engine: unable to complete protocol\n", stderr);
        return EXIT_FAILURE;
    }
}
