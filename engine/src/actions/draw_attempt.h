#pragma once

#include "db.h"
#include "game_time.h"
#include "rng.h"

#include <nlohmann/json.hpp>

namespace inudoge::actions {

// Declaration order matters: acquire the write lock before reading the clock.
// Only an eligible draw keeps the transaction open for sampling and recording.
struct DrawAttempt {
    db::WriteTransaction transaction;
    const GameTime time;
    const db::DrawPlayer player;
    std::optional<std::string> today_id;

    DrawAttempt(db::Database& connection, std::string_view user_id, int reset_hour,
                const GameClock& clock = std::chrono::system_clock::now);
};

// Internal entry for deterministic clock and sampling tests. An empty RNG
// defers production seeding until an eligible draw passes content validation.
nlohmann::json draw_for_player(db::Database& connection, const std::filesystem::path& data_dir,
                               std::string_view user_id, const GameClock& clock,
                               UniformInt rng = {});

}  // namespace inudoge::actions
