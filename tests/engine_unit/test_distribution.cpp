#include "game_time.h"
#include "probability.h"
#include "rng.h"

#include <doctest/doctest.h>

#include <array>
#include <cmath>
#include <sstream>

namespace {
using namespace inudoge;

constexpr int seed = 12345;
constexpr int samples = 100000;
constexpr double alpha = 0.01;

template<std::size_t N>
void check_distribution(const std::array<int, N>& observed, const std::array<double, N>& probabilities) {
    std::ostringstream counts;
    double chi_square = 0;
    int categories = 0;
    for (std::size_t i = 0; i < N; ++i) {
        const double expected = samples * probabilities[i];
        counts << " [" << i << "] " << expected << "/" << observed[i];
        if (expected > 0) {
            ++categories;
            const double diff = observed[i] - expected;
            chi_square += diff * diff / expected;
        }
    }
    const int df = categories - 1;
    INFO("seed=" << seed << " expected/observed:" << counts.str()
         << " chi-square=" << chi_square << " df=" << df);
    for (std::size_t i = 0; i < N; ++i) {
        if (probabilities[i] == 0) {
            CHECK(observed[i] == 0);
        } else {
            REQUIRE(samples * probabilities[i] >= 5);
        }
    }
    // Exact upper tails for the two degrees of freedom used by these fixtures.
    REQUIRE((df == 2 || df == 4));
    const double half = chi_square / 2;
    const double p = std::exp(-half) * (df == 4 ? 1 + half : 1);
    CHECK(p >= alpha);
}

TEST_CASE("0305 AC6: fixed-state rarity and same-rarity card distributions") {
    using namespace std::chrono;
    const auto time = read_game_time(9, [] { return sys_days{2026y/August/15} + 9h; });
    REQUIRE(time.event_at == "2026-08-15T09:00:00Z");
    const auto rng = make_rng(std::mt19937_64{seed});

    SUBCASE("draw 51 after 50 misses") {
        const GameSettings settings{9, {4000, 3600, 1800, 400, 200}, {50, 200, 10000}};
        const int rate = ur_rate_bp(settings, 50);
        std::array<int, 5> observed{};
        for (int i = 0; i < samples; ++i) {
            ++observed.at(static_cast<std::size_t>(roll_rarity(settings, rate, rng)));
        }
        // C§3.2: 96% split in the original 40:36:18:4 ratio.
        check_distribution(observed, {0.96 * 40 / 98, 0.96 * 36 / 98, 0.96 * 18 / 98,
                                      0.96 * 4 / 98, 0.04});
    }
    SUBCASE("zero-probability R and UR") {
        const GameSettings settings{9, {5000, 0, 3000, 2000, 0}, {50, 200, 10000}};
        const int rate = ur_rate_bp(settings, 0);
        std::array<int, 5> observed{};
        for (int i = 0; i < samples; ++i) {
            ++observed.at(static_cast<std::size_t>(roll_rarity(settings, rate, rng)));
        }
        check_distribution(observed, {0.5, 0, 0.3, 0.2, 0});
    }
    SUBCASE("three cards of a single rarity") {
        const std::array weights{1, 1, 3};
        std::array<int, 3> observed{};
        for (int i = 0; i < samples; ++i) {
            ++observed.at(roll_card(weights, rng));
        }
        check_distribution(observed, {0.2, 0.2, 0.6});
    }
}

}  // namespace
