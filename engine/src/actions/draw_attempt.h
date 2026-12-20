#pragma once

#include "db.h"
#include "game_time.h"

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

}  // namespace inudoge::actions
