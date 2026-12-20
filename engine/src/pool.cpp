#include "pool.h"

#include <nlohmann/json.hpp>

#include <fstream>
#include <string>

namespace inudoge {
namespace {

using Json = nlohmann::json;

std::uint64_t nonnegative(const Json& value) {
    // Check unsigned first: is_number_integer() includes both integer types.
    if (value.is_number_unsigned()) {
        return value.get<std::uint64_t>();
    }
    if (!value.is_number_integer() || value.get<std::int64_t>() < 0) {
        throw SettingsError{};
    }
    return value.get<std::uint64_t>();
}

int bounded(const Json& value, unsigned maximum, unsigned minimum = 0) {
    const auto number = nonnegative(value);
    if (number < minimum || number > maximum) {
        throw SettingsError{};
    }
    return static_cast<int>(number);
}

GameSettings validate_settings(const Json& root) {
    const auto& rates = root.at("rarity_rates_bp");
    const auto& pity = root.at("ur_pity");
    if (!rates.is_object() || !pity.is_object() || root.contains("page_size")) {
        throw SettingsError{};
    }

    const GameSettings settings{
        bounded(root.at("daily_reset_utc_hour"), 23),
        {bounded(rates.at("N"), 10000), bounded(rates.at("R"), 10000),
         bounded(rates.at("SR"), 10000), bounded(rates.at("SSR"), 10000),
         bounded(rates.at("UR"), 10000)},
        {nonnegative(pity.at("start_after_misses")),
         bounded(pity.at("increase_per_miss_bp"), 10000, 1),
         bounded(pity.at("max_rate_bp"), 10000)}
    };

    const auto& bp = settings.rarity_rates_bp;
    const int non_ur = bp.n + bp.r + bp.sr + bp.ssr;
    if (non_ur == 0 || non_ur + bp.ur != 10000 || settings.ur_pity.max_rate_bp < bp.ur) {
        throw SettingsError{};
    }
    return settings;
}

}  // namespace

GameSettings load_settings(const std::filesystem::path& data_dir) {
    const auto path = data_dir / "config" / "settings.json";
    std::error_code ec;
    if (!data_dir.is_absolute() || !std::filesystem::is_regular_file(path, ec)) {
        throw SettingsError{};
    }

    std::ifstream file(path, std::ios::binary);
    std::string input;
    // A literal NUL terminates the JSON lexer early. Only accept actual EOF.
    if (!std::getline(file, input, '\0') || !file.eof()) {
        throw SettingsError{};
    }
    try {
        return validate_settings(Json::parse(input));
    } catch (const Json::exception&) {
        throw SettingsError{};
    }
}

}  // namespace inudoge
