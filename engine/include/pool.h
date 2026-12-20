#pragma once

#include <cstdint>
#include <filesystem>
#include <stdexcept>

namespace inudoge {

struct GameSettings {
    int daily_reset_utc_hour;
    struct {
        int n, r, sr, ssr, ur;
    } rarity_rates_bp;
    struct {
        std::uint64_t start_after_misses;
        int increase_per_miss_bp;
        int max_rate_bp;
    } ur_pity;
};

struct SettingsError : std::runtime_error {
    SettingsError() : std::runtime_error("CONFIG_ERROR") {}
};

// E§5.8: independent of pool.json. Throws SettingsError on invalid settings.
GameSettings load_settings(const std::filesystem::path& data_dir);

}  // namespace inudoge
