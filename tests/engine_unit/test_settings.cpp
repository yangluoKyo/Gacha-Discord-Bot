#include "pool.h"

#include <doctest/doctest.h>
#include <nlohmann/json.hpp>

#include <filesystem>
#include <fstream>
#include <limits>
#include <random>
#include <string>

namespace {
namespace fs = std::filesystem;
using Json = nlohmann::json;
using inudoge::load_settings;
using inudoge::SettingsError;

struct SettingsFiles {
    fs::path dir = fs::temp_directory_path() /
                   ("inudoge_settings_" + std::to_string(std::random_device{}()));
    fs::path path = dir / "config" / "settings.json";
    Json valid = {
        {"daily_reset_utc_hour", 9},
        {"rarity_rates_bp", {{"N", 4000}, {"R", 3600}, {"SR", 1800}, {"SSR", 400}, {"UR", 200}}},
        {"ur_pity", {{"start_after_misses", 50}, {"increase_per_miss_bp", 200}, {"max_rate_bp", 10000}}}
    };

    SettingsFiles() {
        REQUIRE(fs::create_directory(dir));
        REQUIRE(fs::create_directory(dir / "config"));
    }

    ~SettingsFiles() {
        std::error_code ec;
        fs::remove_all(dir, ec);
    }

    void write(const std::string& input) const {
        std::ofstream file(path, std::ios::binary);
        file << input;
        file.close();
        REQUIRE(file.good());
    }

    inudoge::GameSettings read(const Json& settings) const {
        write(settings.dump());
        return load_settings(dir);
    }

    void reject(const Json& settings) const {
        CAPTURE(settings.dump());
        CHECK_THROWS_WITH_AS(read(settings), "CONFIG_ERROR", SettingsError);
    }
};

TEST_CASE_FIXTURE(SettingsFiles, "settings paths") {
    for (const auto& bad : {fs::path{}, fs::path{"."}, dir / "missing", dir}) {
        CHECK_THROWS_WITH_AS(load_settings(bad), "CONFIG_ERROR", SettingsError);
    }
    REQUIRE(fs::create_directory(path));
    CHECK_THROWS_AS(load_settings(dir), SettingsError);
    REQUIRE(fs::remove(path));
    for (const auto& input : {"", "{", "NaN", "Infinity", "1e999", "{}", "[]", "null"}) {
        write(input);
        CHECK_THROWS_WITH_AS(load_settings(dir), "CONFIG_ERROR", SettingsError);
    }
    write(valid.dump() + '\0' + "junk");
    CHECK_THROWS_AS(load_settings(dir), SettingsError);
    write(valid.dump() + "{}");
    CHECK_THROWS_AS(load_settings(dir), SettingsError);
    CHECK_THROWS_AS(load_settings(path), SettingsError);
}

TEST_CASE_FIXTURE(SettingsFiles, "settings isolation") {
    const auto defaults = read(valid);
    CHECK(defaults.daily_reset_utc_hour == 9);
    CHECK(defaults.rarity_rates_bp.n == 4000);
    CHECK(defaults.rarity_rates_bp.r == 3600);
    CHECK(defaults.rarity_rates_bp.sr == 1800);
    CHECK(defaults.rarity_rates_bp.ssr == 400);
    CHECK(defaults.rarity_rates_bp.ur == 200);
    CHECK(defaults.ur_pity.start_after_misses == 50);
    CHECK(defaults.ur_pity.increase_per_miss_bp == 200);
    CHECK(defaults.ur_pity.max_rate_bp == 10000);
    REQUIRE((std::ofstream(dir / "config" / "pool.json") << "{").good());
    valid["daily_reset_utc_hour"] = 17;
    CHECK(read(valid).daily_reset_utc_hour == 17);
}

TEST_CASE_FIXTURE(SettingsFiles, "settings shape") {
    for (const auto& [key, value] : valid.items()) {
        auto bad = valid;
        bad.erase(key);
        reject(bad);
        if (value.is_object()) {
            bad[key] = Json::array();
            reject(bad);
            for (const auto& field : value.items()) {
                bad = valid;
                bad[key].erase(field.key());
                reject(bad);
            }
        }
    }
    valid["page_size"] = 10;
    reject(valid);
}

TEST_CASE_FIXTURE(SettingsFiles, "settings integers") {
    for (int hour : {0, 23}) {
        valid["daily_reset_utc_hour"] = hour;
        CHECK(read(valid).daily_reset_utc_hour == hour);
    }
    for (const Json& value : Json::array({-1, 24, 4294967305ULL, std::numeric_limits<std::uint64_t>::max()})) {
        valid["daily_reset_utc_hour"] = value;
        reject(valid);
    }
    valid["daily_reset_utc_hour"] = 1;
    for (const auto& field : {"/daily_reset_utc_hour", "/rarity_rates_bp/N", "/rarity_rates_bp/R",
                              "/rarity_rates_bp/SR", "/rarity_rates_bp/SSR", "/rarity_rates_bp/UR",
                              "/ur_pity/start_after_misses", "/ur_pity/increase_per_miss_bp",
                              "/ur_pity/max_rate_bp"}) {
        const Json::json_pointer pointer(field);
        const auto number = valid.at(pointer);
        for (const Json& value : Json::array({nullptr, true, number.dump(), number.get<double>(), 1.5})) {
            auto bad = valid;
            bad[pointer] = value;
            reject(bad);
        }
    }
    for (const auto& token : {"NaN", "Infinity", "-Infinity", "1e999", "1e0"}) {
        auto input = valid.dump();
        input.replace(input.find(":1,") + 1, 1, token);
        write(input);
        CHECK_THROWS_WITH_AS(load_settings(dir), "CONFIG_ERROR", SettingsError);
    }
}

TEST_CASE_FIXTURE(SettingsFiles, "settings rates") {
    auto& rates = valid["rarity_rates_bp"];
    for (int n : {3999, 4001, -1, 10001}) {
        rates["N"] = n;
        reject(valid);
    }
    rates = {{"N", 0}, {"R", 0}, {"SR", 0}, {"SSR", 0}, {"UR", 10000}};
    reject(valid);
    rates["N"] = 1;
    rates["UR"] = 9999;
    CHECK(read(valid).rarity_rates_bp.ur == 9999);
    rates["N"] = 10000;
    rates["UR"] = 0;
    valid["ur_pity"]["max_rate_bp"] = 0;
    CHECK(read(valid).rarity_rates_bp.n == 10000);
    rates["N"] = 10001;
    rates["R"] = -1;
    reject(valid);
}

TEST_CASE_FIXTURE(SettingsFiles, "settings pity") {
    auto& pity = valid["ur_pity"];
    pity["start_after_misses"] = -1;
    reject(valid);
    const auto large = std::numeric_limits<std::uint64_t>::max();
    pity["start_after_misses"] = large;
    CHECK(read(valid).ur_pity.start_after_misses == large);
    pity["start_after_misses"] = 0;
    CHECK(read(valid).ur_pity.start_after_misses == 0);
    for (int increase : {-1, 0, 10001}) {
        pity["increase_per_miss_bp"] = increase;
        reject(valid);
    }
    for (int increase : {1, 10000}) {
        pity["increase_per_miss_bp"] = increase;
        CHECK(read(valid).ur_pity.increase_per_miss_bp == increase);
    }
    for (int cap : {199, 10001}) {
        pity["max_rate_bp"] = cap;
        reject(valid);
    }
    for (int cap : {200, 10000}) {
        pity["max_rate_bp"] = cap;
        CHECK(read(valid).ur_pity.max_rate_bp == cap);
    }
}
}  // namespace
