#pragma once

#include <chrono>
#include <functional>
#include <string>

namespace inudoge {

using GameClock = std::function<std::chrono::system_clock::time_point()>;

struct GameTime {
    std::string draw_day;
    std::string event_at;
    std::string next_draw_at;
};

// E§7.1: draw calls this once after acquiring the write transaction.
// The settings loader validates daily_reset_utc_hour (0..23).
GameTime read_game_time(int daily_reset_utc_hour,
                        const GameClock& clock = std::chrono::system_clock::now);

}  // namespace inudoge
