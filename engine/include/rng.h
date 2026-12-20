#pragma once

#include "models.h"
#include "pool.h"

#include <cstddef>
#include <cstdint>
#include <functional>
#include <random>
#include <span>

namespace inudoge {

// Draw a uniform integer in [0, bound). Tests can inject an engine or a fake.
using UniformInt = std::function<std::uint64_t(std::uint64_t bound)>;
UniformInt make_rng(std::mt19937_64 engine = std::mt19937_64{std::random_device{}()});

Rarity roll_rarity(const GameSettings& settings, int ur_rate_bp, const UniformInt& rng);
// Index into the caller's stable list of all enabled cards of the chosen rarity.
std::size_t roll_card(std::span<const int> weights, const UniformInt& rng);

}  // namespace inudoge
