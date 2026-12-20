#include "game_time.h"

#include <doctest/doctest.h>

namespace {

using namespace std::chrono;
using inudoge::read_game_time;

TEST_CASE("game time: single read even when the clock crosses reset") {
    int calls = 0;
    const auto result = read_game_time(9, [&] {
        return sys_days{2026y/August/15} + 9h - 1ms + seconds{calls++};
    });
    CHECK(calls == 1);
    CHECK(result.draw_day == "2026-08-14");
    CHECK(result.event_at == "2026-08-15T08:59:59Z");
    CHECK(result.next_draw_at == "2026-08-15T09:00:00Z");
}

TEST_CASE("game time: system clock supplies the production event time") {
    const auto before = system_clock::now();
    const auto result = read_game_time(9);
    const auto after = system_clock::now();
    CHECK(result.event_at >= read_game_time(9, [before] { return before; }).event_at);
    CHECK(result.event_at <= read_game_time(9, [after] { return after; }).event_at);
}

TEST_CASE("game time: default reset at 09 UTC") {
    const auto before = read_game_time(9, [] { return sys_days{2026y/August/15} + 8h + 59min + 59s; });
    CHECK(before.draw_day == "2026-08-14");
    CHECK(before.event_at == "2026-08-15T08:59:59Z");
    CHECK(before.next_draw_at == "2026-08-15T09:00:00Z");

    const auto at = read_game_time(9, [] { return sys_days{2026y/August/15} + 9h; });
    CHECK(at.draw_day == "2026-08-15");
    CHECK(at.event_at == "2026-08-15T09:00:00Z");
    CHECK(at.next_draw_at == "2026-08-16T09:00:00Z");
}

TEST_CASE("game time: custom reset at 23 UTC across leap day") {
    const auto before = read_game_time(23, [] { return sys_days{2024y/March/1} + 23h - 1s; });
    CHECK(before.draw_day == "2024-02-29");
    CHECK(before.event_at == "2024-03-01T22:59:59Z");
    CHECK(before.next_draw_at == "2024-03-01T23:00:00Z");

    const auto at = read_game_time(23, [] { return sys_days{2024y/March/1} + 23h; });
    CHECK(at.draw_day == "2024-03-01");
    CHECK(at.next_draw_at == "2024-03-02T23:00:00Z");
}

TEST_CASE("game time: custom reset at midnight UTC across New Year") {
    const auto before = read_game_time(0, [] { return sys_days{2027y/January/1} - 1s; });
    CHECK(before.draw_day == "2026-12-31");
    CHECK(before.next_draw_at == "2027-01-01T00:00:00Z");

    const auto at = read_game_time(0, [] { return sys_days{2027y/January/1}; });
    CHECK(at.draw_day == "2027-01-01");
    CHECK(at.event_at == "2027-01-01T00:00:00Z");
    CHECK(at.next_draw_at == "2027-01-02T00:00:00Z");
}

}  // namespace
