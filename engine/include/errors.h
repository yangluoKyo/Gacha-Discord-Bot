#pragma once

#include <nlohmann/json.hpp>
#include <stdexcept>
#include <string_view>

namespace inudoge {

// Keep diagnostics independent of request data, paths and exception text.
inline nlohmann::json failure(std::string_view code) {
    static constexpr struct {
        std::string_view code;
        std::string_view message;
    } errors[] = {
        {"INVALID_JSON", "Expected a single JSON object."},
        {"UNSUPPORTED_PROTOCOL_VERSION", "Unsupported protocol version."},
        {"INVALID_ACTION", "Invalid action."},
        {"INVALID_USER_ID", "Invalid user ID."},
        {"INVALID_ARGUMENT", "Invalid request argument."},
        {"CONFIG_ERROR", "Invalid configuration."},
        {"ALREADY_DREW_TODAY", "User already used today's draw."},
        {"PAGE_OUT_OF_RANGE", "Inventory page out of range."},
        {"POOL_INVALID", "Invalid card pool."},
        {"POOL_EMPTY", "No enabled cards."},
        {"CARD_NOT_FOUND", "Card not found."},
        {"DB_ERROR", "Database operation failed."},
        {"MIGRATION_ERROR", "Migration validation or execution failed."},
        {"SCHEMA_OUTDATED", "Database schema is outdated."},
        {"SCHEMA_TOO_NEW", "Database schema is newer than this engine supports."},
        {"INTERNAL_ERROR", "Internal engine error."},
    };
    for (const auto& error : errors) {
        if (error.code == code) {
            return {{"ok", false}, {"error_code", code}, {"message", error.message}};
        }
    }
    throw std::logic_error("Unknown engine error code");
}

}  // namespace inudoge
