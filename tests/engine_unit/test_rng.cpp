#include "rng.h"

#include <doctest/doctest.h>

#include <array>
#include <initializer_list>
#include <stdexcept>
#include <vector>

namespace {
using namespace inudoge;

struct Roll {
    std::uint64_t bound;
    std::uint64_t value;
};

void check_rarity(const GameSettings& settings, int rate, std::initializer_list<Roll> rolls,
                  Rarity expected) {
    auto next = rolls.begin();
    const UniformInt fake = [&](std::uint64_t bound) {
        REQUIRE(next != rolls.end());
        CHECK(bound == next->bound);
        return (next++)->value;
    };
    CHECK(roll_rarity(settings, rate, fake) == expected);
    CHECK(next == rolls.end());
}

TEST_CASE("0305 AC3 AC5: UR uses a strict cutoff and non-UR uses a separate roll") {
    const GameSettings settings{9, {4000, 3600, 1800, 400, 200}, {50, 200, 10000}};
    check_rarity(settings, 400, {{10000, 399}}, Rarity::UR);
    check_rarity(settings, 400, {{10000, 400}, {9800, 0}}, Rarity::N);
    check_rarity(settings, 400, {{10000, 9999}, {9800, 3999}}, Rarity::N);
    check_rarity(settings, 400, {{10000, 400}, {9800, 4000}}, Rarity::R);
    check_rarity(settings, 400, {{10000, 400}, {9800, 7599}}, Rarity::R);
    check_rarity(settings, 400, {{10000, 400}, {9800, 7600}}, Rarity::SR);
    check_rarity(settings, 400, {{10000, 400}, {9800, 9399}}, Rarity::SR);
    check_rarity(settings, 400, {{10000, 400}, {9800, 9400}}, Rarity::SSR);
    check_rarity(settings, 400, {{10000, 400}, {9800, 9799}}, Rarity::SSR);
    check_rarity(settings, 10000, {{10000, 9999}}, Rarity::UR);
}

TEST_CASE("0305 AC3: zero UR and zero non-UR weights occupy no interval") {
    const GameSettings settings{9, {0, 1, 0, 9999, 0}, {50, 200, 10000}};
    check_rarity(settings, 0, {{10000, 0}, {10000, 0}}, Rarity::R);
    check_rarity(settings, 0, {{10000, 0}, {10000, 1}}, Rarity::SSR);
}

TEST_CASE("0305 AC4: ordered card intervals and equally weighted cards") {
    const std::array weights{1, 1, 3};
    const std::array equal{1, 1, 1, 1, 1};
    const std::array<std::size_t, 5> expected{0, 1, 2, 2, 2};
    for (std::size_t i = 0; i < expected.size(); ++i) {
        int calls = 0;
        const UniformInt fake = [&](std::uint64_t bound) {
            ++calls;
            CHECK(bound == 5);
            return i;
        };
        CHECK(roll_card(weights, fake) == expected[i]);
        CHECK(calls == 1);
        CHECK(roll_card(equal, fake) == i);
        CHECK(calls == 2);
    }
}

TEST_CASE("0305 AC4: reject invalid totals and weights before consuming randomness") {
    const UniformInt unused = [](std::uint64_t) {
        FAIL_CHECK("Invalid weights consumed randomness");
        return 0;
    };
    CHECK_THROWS_AS(roll_card({}, unused), SettingsError);
    for (int bad : {-1, 0, 10001}) {
        const std::array weights{1, bad};
        CHECK_THROWS_AS(roll_card(weights, unused), SettingsError);
    }
    const std::vector<int> large(430000, 10000);
    CHECK(roll_card(large, [](std::uint64_t bound) {
        CHECK(bound == 4300000000ULL);
        return bound - 1;
    }) == large.size() - 1);
}

TEST_CASE("0305 AC5: production source and injected engines use half-open ranges") {
    const auto production = make_rng();
    CHECK(production(1) == 0);
    CHECK(production(10000) < 10000);
    CHECK_THROWS_AS(production(0), std::invalid_argument);
    const auto first = make_rng(std::mt19937_64{12345});
    const auto second = make_rng(std::mt19937_64{12345});
    for (auto bound : {1ULL, 5ULL, 9800ULL, 10000ULL, 4300000000ULL}) {
        const auto value = first(bound);
        CHECK(value < bound);
        CHECK(value == second(bound));
    }
}

}  // namespace
