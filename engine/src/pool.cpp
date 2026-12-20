#include "pool.h"
#include "content.h"
#include "probability.h"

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

EnabledSeries load_pool(const std::filesystem::path& data_dir) {
    try {
        const auto root = content::read_json(data_dir / "config" / "pool.json", "POOL_INVALID");
        const auto& series = root.at("series");
        if (!series.is_object()) {
            throw ContentError("POOL_INVALID");
        }
        EnabledSeries enabled;
        for (const auto& [key, entry] : series.items()) {
            if (!content::valid_series(key) || !entry.at("active").is_boolean()) {
                throw ContentError("POOL_INVALID");
            }
            // Check even inactive references. Parsing the contents belongs to load_cards().
            content::open_file(data_dir / "cards" / key / "cards.json", "POOL_INVALID");
            if (entry.at("active").get<bool>()) {
                enabled.insert(key);
            }
        }
        return enabled;
    } catch (const Json::exception&) {
        throw ContentError("POOL_INVALID");
    }
}

ActivePool build_active_pool(const CardRepository& cards, const EnabledSeries& enabled,
                             const GameSettings& settings) {
    ActivePool pool;
    // The repository's string keys give stable order independent of directory iteration.
    for (const auto& [id, card] : cards) {
        if (enabled.contains(card.series)) {
            auto& group = pool[card.rarity];
            group.ids.push_back(id);
            group.weights.push_back(card.weight);
        }
    }
    if (pool.empty()) {
        throw ContentError("POOL_EMPTY");
    }
    for (const auto rarity : reachable_rarities(settings)) {
        if (!pool.contains(rarity)) {
            throw ContentError("POOL_INVALID");
        }
    }
    return pool;
}

}  // namespace inudoge
