#include "validator.h"

#include <algorithm>
#include <string>

namespace inudoge {
namespace {

using Json = nlohmann::json;

bool decimal_id(const Json& id) {
    if (!id.is_string()) {
        return false;
    }
    const auto& text = id.get_ref<const std::string&>();
    return !text.empty() && std::ranges::all_of(text, [](char c) {
        return c >= '0' && c <= '9';
    });
}

bool valid_series(const Json& series) {
    if (!series.is_string()) {
        return false;
    }
    const auto& text = series.get_ref<const std::string&>();
    return !text.empty() && text.size() <= 32 && std::ranges::all_of(text, [](char c) {
        return (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '-';
    });
}

// Avoid narrowing unsigned values or comparing them as signed integers.
bool positive(const Json& value) {
    return value.is_number_unsigned() ? value.get<Json::number_unsigned_t>() != 0
                                      : value.is_number_integer() && value > 0;
}

bool valid_inventory(const Command& command) {
    const auto& fields = command.fields;
    const auto& size = fields.at("page_size");
    if (!positive(fields.at("page")) || !positive(size) ||
        size.get<Json::number_unsigned_t>() > 50) {
        return false;
    }
    const auto& rarity = fields.at("rarity");
    if (command.raw.contains("rarity") && rarity != "N" && rarity != "R" &&
        rarity != "SR" && rarity != "SSR" && rarity != "UR") {
        return false;
    }
    if (command.raw.contains("series") && !valid_series(fields.at("series"))) {
        return false;
    }
    const auto& sort = fields.at("sort");
    const auto& order = fields.at("order");
    return (sort == "id" || sort == "rarity" || sort == "obtained") &&
           (order == "asc" || order == "desc");
}

}  // namespace

std::optional<std::string_view> validate(const Command& command) {
    if (!command.raw.is_object()) {
        return "INVALID_JSON";
    }
    const auto& fields = command.fields;
    if (!fields.contains("protocol_version") || !fields.at("protocol_version").is_number_integer()) {
        return "INVALID_ARGUMENT";
    }
    if (fields.at("protocol_version") != 1) {
        return "UNSUPPORTED_PROTOCOL_VERSION";
    }
    if (!fields.contains("action")) {
        return "INVALID_ACTION";
    }
    const auto& action = fields.at("action");
    const bool inventory = action == "inventory";
    const bool player = inventory || action == "draw" || action == "profile";
    if (!player && action != "health" && action != "migrate") {
        return "INVALID_ACTION";
    }
    if (player && (!fields.contains("user_id") || !decimal_id(fields.at("user_id")))) {
        return "INVALID_USER_ID";
    }
    if (inventory && !valid_inventory(command)) {
        return "INVALID_ARGUMENT";
    }

    for (auto it = command.raw.begin(); it != command.raw.end(); ++it) {
        const auto& key = it.key();
        if (key == "protocol_version" || key == "action" || (player && key == "user_id")) {
            continue;
        }
        if (inventory && (key == "page" || key == "page_size" || key == "rarity" ||
                          key == "series" || key == "sort" || key == "order")) {
            continue;
        }
        return "INVALID_ARGUMENT";
    }
    return std::nullopt;
}

}  // namespace inudoge
