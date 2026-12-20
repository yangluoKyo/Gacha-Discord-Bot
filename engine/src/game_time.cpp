#include "game_time.h"

#include <cstdio>

namespace inudoge {
namespace {

using namespace std::chrono;

std::string date_string(sys_days day) {
    const year_month_day date{day};
    char buffer[16];
    std::snprintf(buffer, sizeof buffer, "%04d-%02u-%02u",
                  int(date.year()), unsigned(date.month()), unsigned(date.day()));
    return buffer;
}

std::string timestamp(sys_seconds instant) {
    const auto day = floor<days>(instant);
    const hh_mm_ss time{instant - day};
    char suffix[16];
    std::snprintf(suffix, sizeof suffix, "T%02d:%02d:%02dZ",
                  int(time.hours().count()), int(time.minutes().count()),
                  int(time.seconds().count()));
    return date_string(day) + suffix;
}

}  // namespace

GameTime read_game_time(int daily_reset_utc_hour, const GameClock& clock) {
    using namespace std::chrono;
    const auto now = floor<seconds>(clock());
    // C§5.2: shift reset to midnight, then undo the shift for the next reset.
    const hours offset{daily_reset_utc_hour};
    const auto day = floor<days>(now - offset);
    return {date_string(day), timestamp(now), timestamp(day + days{1} + offset)};
}

}  // namespace inudoge
