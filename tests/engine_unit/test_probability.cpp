#include "probability.h"
#include "rng.h"

#include <doctest/doctest.h>

#include <limits>
#include <stdexcept>

namespace {
using namespace inudoge;

constexpr GameSettings defaults{9, {4000, 3600, 1800, 400, 200}, {50, 200, 10000}};
constexpr auto largest = std::numeric_limits<std::uint64_t>::max();

TEST_CASE("0305 AC1: default pity guarantees draw 99 even with the highest rolls") {
    const UniformInt highest = [](std::uint64_t bound) { return bound - 1; };
    std::uint64_t streak = 0;
    for (int draw = 1; draw <= 99; ++draw) {
        CAPTURE(draw);
        const int current = ur_rate_bp(defaults, streak);
        CHECK(current == (draw <= 50 ? 200 : (draw - 49) * 200));
        const auto result = roll_rarity(defaults, current, highest);
        CHECK(result == (draw == 99 ? Rarity::UR : Rarity::SSR));
        streak = next_streak(streak, result);
        CHECK(streak == (draw == 99 ? 0 : static_cast<std::uint64_t>(draw)));
    }
    CHECK(ur_rate_bp(defaults, streak) == 200);
}

TEST_CASE("0305 AC1: custom pity uses the pre-draw streak and caps before overflow") {
    auto settings = defaults;
    settings.ur_pity = {2, 175, 600};
    CHECK(ur_rate_bp(settings, 1) == 200);
    CHECK(ur_rate_bp(settings, 2) == 375);
    const int current = ur_rate_bp(settings, 3);
    CHECK(current == 550);
    CHECK(ur_rate_bp(settings, next_streak(3, Rarity::N)) == 600);
    CHECK(ur_rate_bp(settings, next_streak(3, Rarity::UR)) == 200);
    CHECK(ur_rate_bp(settings, largest) == 600);

    settings.ur_pity = {largest, 1, 10000};
    CHECK(ur_rate_bp(settings, largest - 1) == 200);
    CHECK(ur_rate_bp(settings, largest) == 201);
    settings.ur_pity = {0, 10000, 10000};
    CHECK(ur_rate_bp(settings, 0) == 10000);
    CHECK(ur_rate_bp(settings, largest) == 10000);
    settings.ur_pity = {0, 1, 200};
    CHECK(ur_rate_bp(settings, largest) == 200);
    CHECK(next_streak(largest, Rarity::UR) == 0);
    CHECK_THROWS_AS(next_streak(largest, Rarity::R), std::overflow_error);
}

TEST_CASE("0305 AC2: reachable rarities cover all streaks including pity-only UR") {
    const std::set all{Rarity::N, Rarity::R, Rarity::SR, Rarity::SSR, Rarity::UR};
    CHECK(reachable_rarities(defaults) == all);
    GameSettings settings{9, {0, 9000, 0, 1000, 0}, {largest, 1, 1}};
    const std::set with_pity{Rarity::R, Rarity::SSR, Rarity::UR};
    CHECK(reachable_rarities(settings) == with_pity);
    settings.ur_pity.max_rate_bp = 0;
    const std::set without_ur{Rarity::R, Rarity::SSR};
    CHECK(reachable_rarities(settings) == without_ur);
    settings.ur_pity = {0, 10000, 10000};
    CHECK(reachable_rarities(settings) == std::set{Rarity::UR});
    settings.ur_pity.start_after_misses = 1;
    CHECK(reachable_rarities(settings) == with_pity);
}

}  // namespace
