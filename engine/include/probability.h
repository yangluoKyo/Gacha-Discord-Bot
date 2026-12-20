#pragma once

#include "models.h"
#include "pool.h"

#include <cstdint>
#include <set>

namespace inudoge {

// Accepts validated settings. For an unregistered profile use the base UR rate directly.
int ur_rate_bp(const GameSettings& settings, std::uint64_t non_ur_streak);
std::uint64_t next_streak(std::uint64_t non_ur_streak, Rarity result);
std::set<Rarity> reachable_rarities(const GameSettings& settings);

}  // namespace inudoge
