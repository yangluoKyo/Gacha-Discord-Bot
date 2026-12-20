#include "probability.h"

#include <limits>
#include <stdexcept>

namespace inudoge {

int ur_rate_bp(const GameSettings& settings, std::uint64_t non_ur_streak) {
    const int base = settings.rarity_rates_bp.ur;
    const auto& pity = settings.ur_pity;
    if (non_ur_streak < pity.start_after_misses) {
        return base;
    }

    // The threshold itself earns one step. Bound the offset before adding that
    // step, even when the streak is UINT64_MAX or the cap equals the base.
    const auto offset = non_ur_streak - pity.start_after_misses;
    const int full_steps = (pity.max_rate_bp - base) / pity.increase_per_miss_bp;
    if (offset >= static_cast<std::uint64_t>(full_steps)) {
        return pity.max_rate_bp;
    }
    return base + (static_cast<int>(offset) + 1) * pity.increase_per_miss_bp;
}

std::uint64_t next_streak(std::uint64_t non_ur_streak, Rarity result) {
    if (result == Rarity::UR) {
        return 0;
    }
    if (non_ur_streak == std::numeric_limits<std::uint64_t>::max()) {
        throw std::overflow_error("Non-UR streak overflow");
    }
    return non_ur_streak + 1;
}

std::set<Rarity> reachable_rarities(const GameSettings& settings) {
    std::set<Rarity> result;
    // A positive increment eventually makes UR possible unless capped at zero.
    if (settings.ur_pity.max_rate_bp > 0) {
        result.insert(Rarity::UR);
    }
    // The minimum UR rate occurs at streak zero, including a zero threshold.
    if (ur_rate_bp(settings, 0) < 10000) {
        const auto& rates = settings.rarity_rates_bp;
        if (rates.n > 0) result.insert(Rarity::N);
        if (rates.r > 0) result.insert(Rarity::R);
        if (rates.sr > 0) result.insert(Rarity::SR);
        if (rates.ssr > 0) result.insert(Rarity::SSR);
    }
    return result;
}

}  // namespace inudoge
