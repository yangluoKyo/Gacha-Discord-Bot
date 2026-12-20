#include "rng.h"

#include <array>
#include <limits>
#include <stdexcept>

namespace inudoge {
namespace {

std::size_t weighted_index(std::span<const int> weights, int minimum, const UniformInt& rng) {
    std::uint64_t total = 0;
    for (int weight : weights) {
        if (weight < minimum || weight > 10000) {
            throw SettingsError{};
        }
        const auto value = static_cast<std::uint64_t>(weight);
        if (value > std::numeric_limits<std::uint64_t>::max() - total) {
            throw std::overflow_error("Weight sum overflow");
        }
        total += value;
    }
    if (total == 0) {
        throw SettingsError{};
    }

    const auto ticket = rng(total);
    std::uint64_t cumulative = 0;
    for (std::size_t i = 0; i < weights.size(); ++i) {
        cumulative += static_cast<std::uint64_t>(weights[i]);
        if (ticket < cumulative) {
            return i;
        }
    }
    throw std::logic_error("Random integer outside weight range");
}

}  // namespace

UniformInt make_rng(std::mt19937_64 engine) {
    return [engine](std::uint64_t bound) mutable {
        if (bound == 0) {
            throw std::invalid_argument("Empty random interval");
        }
        return std::uniform_int_distribution<std::uint64_t>(0, bound - 1)(engine);
    };
}

Rarity roll_rarity(const GameSettings& settings, int ur_rate_bp, const UniformInt& rng) {
    if (ur_rate_bp < 0 || ur_rate_bp > 10000) {
        throw SettingsError{};
    }
    if (rng(10000) < static_cast<std::uint64_t>(ur_rate_bp)) {
        return Rarity::UR;
    }
    const auto& rates = settings.rarity_rates_bp;
    const std::array weights{rates.n, rates.r, rates.sr, rates.ssr};
    constexpr std::array rarities{Rarity::N, Rarity::R, Rarity::SR, Rarity::SSR};
    return rarities[weighted_index(weights, 0, rng)];
}

std::size_t roll_card(std::span<const int> weights, const UniformInt& rng) {
    return weighted_index(weights, 1, rng);
}

}  // namespace inudoge
