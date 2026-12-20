#include "build_info.h"
#include "card_repository.h"
#include "db.h"
#include "game_time.h"
#include "migration.h"
#include "probability.h"
#include "../../engine/src/actions/draw_attempt.h"

#include <doctest/doctest.h>

#include <filesystem>
#include <fstream>
#include <random>

namespace {
using namespace inudoge;
using namespace inudoge::db;
namespace fs = std::filesystem;

constexpr std::string_view player = "123456789012345678";
constexpr std::string_view other = "123456789012345679";
const GameTime first{"2026-08-15", "2026-08-16T02:15:31Z", "2026-08-16T09:00:00Z"};
const GameTime second{"2026-08-16", "2026-08-16T09:00:00Z", "2026-08-17T09:00:00Z"};
const GameTime third{"2026-08-17", "2026-08-17T09:00:00Z", "2026-08-18T09:00:00Z"};
const Card rare{"99999999999999999999", "series_01", "O'Brien 雪", "Snow", Rarity::R, 1, {}};
const Card ultra{"10", "series_02", "Moon", std::nullopt, Rarity::UR, 1, {}};

struct TempDatabase {
    fs::path dir = fs::temp_directory_path() /
                   ("inudoge_draw_" + std::to_string(std::random_device{}()));
    fs::path file = dir / "player.db";

    TempDatabase() {
        REQUIRE(fs::create_directory(dir));
    }
    ~TempDatabase() {
        std::error_code ec;
        fs::remove_all(dir, ec);
    }
    Database migrate() const {
        fs::create_directory(dir / "sql");
        fs::copy_file(fs::path(INUDOGE_ENGINE_SOURCE_DIR) / "sql/001_initial.sql",
                      dir / "sql/001_initial.sql");
        migration::run(file, dir / "sql", EXPECTED_SCHEMA_VERSION, {[] { return first.event_at; }});
        return Database::open(file, OpenMode::ExistingOnly);
    }
};

std::int64_t scalar(Database& db, std::string_view sql) {
    auto query = db.prepare(sql);
    REQUIRE(query.step());
    return query.column_int64(0);
}

DrawUpdate save(Database& db, std::string_view user, const GameTime& time, const Card& card,
                int rate = 200) {
    WriteTransaction tx(db);
    const auto before = load_draw_player(db, user, time);
    const auto result = record_draw(db, before, time, card, rate);
    tx.commit();
    return result;
}

TEST_CASE("0307 AC1: only a write transaction can create a draw player") {
    TempDatabase temp;
    auto db = temp.migrate();
    CHECK_THROWS_AS(load_draw_player(db, player, first), DbError);
    {
        WriteTransaction tx(db);
        const auto before = load_draw_player(db, player, first);
        CHECK(before.user_id == player);
        CHECK(before.total_draws == 0);
        CHECK(before.non_ur_streak == 0);
        CHECK_FALSE(before.last_draw_day.has_value());
        CHECK(scalar(db, "SELECT count(*) FROM users") == 1);
        tx.rollback();
    }
    CHECK(scalar(db, "SELECT count(*) FROM users") == 0);
}

TEST_CASE("0307 AC1: daily lookup is read-only and scoped to both player and day") {
    TempDatabase temp;
    auto db = temp.migrate();
    save(db, player, first, rare);
    save(db, other, first, ultra);
    save(db, player, second, ultra);
    const auto changes = scalar(db, "SELECT total_changes()");
    WriteTransaction tx(db);
    const auto before = load_draw_player(db, player, second);
    CHECK(before.total_draws == 2);
    CHECK(before.non_ur_streak == 0);
    CHECK(before.last_draw_day == second.draw_day);
    CHECK(daily_card_id(db, player, second.draw_day) == ultra.id);
    CHECK(daily_card_id(db, player, first.draw_day) == rare.id);
    CHECK(daily_card_id(db, other, first.draw_day) == ultra.id);
    CHECK_THROWS_AS(daily_card_id(db, other, second.draw_day), DbError);
    tx.rollback();
    CHECK(scalar(db, "SELECT total_changes()") == changes);
}

TEST_CASE("0307 AC2: first draw persists bound identifiers, UTC timestamps and metadata") {
    TempDatabase temp;
    auto db = temp.migrate();
    const auto result = save(db, player, first, rare);
    CHECK(result.is_new);
    CHECK(result.total_draws == 1);
    CHECK(result.non_ur_streak == 1);
    auto reader = Database::open(temp.file, OpenMode::ExistingOnly);
    auto row = reader.prepare(
        "SELECT user_id, total_draws, non_ur_streak, last_draw_day, created_at, updated_at, "
        "card_id, first_obtained_at, card_name, series, rarity, draw_day, drawn_at, ur_rate_bp, "
        "non_ur_streak_before, is_new FROM users JOIN inventory USING(user_id) "
        "JOIN draw_history USING(user_id, card_id)");
    REQUIRE(row.step());
    CHECK(row.column_text(0) == player);
    CHECK(row.column_int64(1) == 1);
    CHECK(row.column_int64(2) == 1);
    CHECK(row.column_text(3) == first.draw_day);
    CHECK(row.column_text(4) == first.event_at);
    CHECK(row.column_text(5) == first.event_at);
    CHECK(row.column_text(6) == rare.id);
    CHECK(row.column_text(7) == first.event_at);
    CHECK(row.column_text(8) == rare.name);
    CHECK(row.column_text(9) == rare.series);
    CHECK(row.column_text(10) == "R");
    CHECK(row.column_text(11) == first.draw_day);
    CHECK(row.column_text(12) == first.event_at);
    CHECK(row.column_int64(13) == 200);
    CHECK(row.column_int64(14) == 0);
    CHECK(row.column_int64(15) == 1);
    CHECK_FALSE(row.step());
}

TEST_CASE("0307 AC3 AC4: duplicate cards preserve first ownership and update pity and history") {
    TempDatabase temp;
    auto db = temp.migrate();
    save(db, player, first, ultra, 10000);
    save(db, player, second, rare, 0);
    const Card* duplicate = nullptr;
    SUBCASE("non-UR increments the streak") { duplicate = &rare; }
    SUBCASE("UR resets the streak") { duplicate = &ultra; }
    REQUIRE(duplicate != nullptr);
    const bool hit = duplicate == &ultra;
    const auto result = save(db, player, third, *duplicate);
    CHECK_FALSE(result.is_new);
    CHECK(result.total_draws == 3);
    CHECK(result.non_ur_streak == (hit ? 0 : 2));
    CHECK(scalar(db, "SELECT count(*) FROM inventory") == 2);
    CHECK(scalar(db, "SELECT count(*) FROM draw_history") == 3);
    auto row = db.prepare(
        "SELECT created_at, updated_at, last_draw_day, total_draws, non_ur_streak, "
        "first_obtained_at, is_new, non_ur_streak_before, ur_rate_bp, rarity "
        "FROM users JOIN inventory USING(user_id) JOIN draw_history USING(user_id, card_id) "
        "ORDER BY draw_day");
    REQUIRE(row.step());
    CHECK(row.column_int64(8) == 10000);
    REQUIRE(row.step());
    CHECK(row.column_int64(8) == 0);
    REQUIRE(row.step());
    CHECK(row.column_text(0) == first.event_at);
    CHECK(row.column_text(1) == third.event_at);
    CHECK(row.column_text(2) == third.draw_day);
    CHECK(row.column_int64(3) == 3);
    CHECK(row.column_int64(4) == result.non_ur_streak);
    CHECK(row.column_text(5) == (hit ? first.event_at : second.event_at));
    CHECK(row.column_int64(6) == 0);
    CHECK(row.column_int64(7) == 1);
    CHECK(row.column_int64(8) == 200);
    CHECK(row.column_text(9) == (hit ? "UR" : "R"));
}

TEST_CASE("0307 AC3 AC5: ignored inventory insert requires this user's exact card") {
    TempDatabase temp;
    auto db = temp.migrate();
    save(db, player, first, rare);
    save(db, other, first, ultra);
    db.exec("CREATE TEMP TRIGGER skip_card BEFORE INSERT ON inventory "
            "BEGIN SELECT RAISE(IGNORE); END");
    CHECK_THROWS_AS(save(db, player, second, ultra), DbError);
    CHECK_FALSE(db.in_transaction());
    CHECK(scalar(db, "SELECT sum(total_draws) FROM users") == 2);
    CHECK(scalar(db, "SELECT count(*) FROM inventory") == 2);
    CHECK(scalar(db, "SELECT count(*) FROM draw_history") == 2);
}

template <typename T>
concept AcceptedRate = requires(Database& db, DrawPlayer player_state, T rate) {
    record_draw(db, player_state, first, rare, rate);
};

TEST_CASE("0307 AC4: reject non-integer inputs at compile time and outliers before writing") {
    static_assert(AcceptedRate<int>);
    static_assert(!AcceptedRate<double> && !AcceptedRate<float> && !AcceptedRate<bool>);
    static_assert(!AcceptedRate<std::nullptr_t> && !AcceptedRate<std::string>);
    TempDatabase temp;
    auto db = temp.migrate();
    WriteTransaction tx(db);
    const auto before = load_draw_player(db, player, first);
    const auto changes = scalar(db, "SELECT total_changes()");
    for (int rate : {-1, 10001}) {
        CHECK_THROWS_AS(record_draw(db, before, first, rare, rate), DbError);
        CHECK(scalar(db, "SELECT total_changes()") == changes);
    }
}

TEST_CASE("0307 AC4: draw 50 stores 200 bp and 49 prior misses, not the next rate") {
    TempDatabase temp;
    auto db = temp.migrate();
    constexpr GameSettings settings{9, {4000, 3600, 1800, 400, 200}, {50, 200, 10000}};
    WriteTransaction tx(db);
    load_draw_player(db, player, first);
    db.prepare("UPDATE users SET total_draws = 49, non_ur_streak = 49").run();
    const auto before = load_draw_player(db, player, first);
    const auto current = ur_rate_bp(settings, before.non_ur_streak);
    const auto result = record_draw(db, before, first, rare, current);
    tx.commit();
    CHECK(result.non_ur_streak == 50);
    CHECK(ur_rate_bp(settings, result.non_ur_streak) == 400);
    CHECK(scalar(db, "SELECT ur_rate_bp FROM draw_history") == 200);
    CHECK(scalar(db, "SELECT non_ur_streak_before FROM draw_history") == 49);
}

TEST_CASE("0307 AC5: history failure rolls back player creation and first ownership") {
    TempDatabase temp;
    auto db = temp.migrate();
    SUBCASE("aborted") {
        db.exec("CREATE TEMP TRIGGER reject_history BEFORE INSERT ON draw_history "
                "BEGIN SELECT RAISE(ABORT, 'history failure'); END");
    }
    SUBCASE("silently ignored") {
        db.exec("CREATE TEMP TRIGGER skip_history BEFORE INSERT ON draw_history "
                "BEGIN SELECT RAISE(IGNORE); END");
    }
    CHECK_THROWS_AS(save(db, player, first, rare), DbError);
    CHECK_FALSE(db.in_transaction());
    CHECK(scalar(db, "SELECT count(*) FROM users") == 0);
    CHECK(scalar(db, "SELECT count(*) FROM inventory") == 0);
    CHECK(scalar(db, "SELECT count(*) FROM draw_history") == 0);
}

TEST_CASE("0307 AC5: daily unique index rolls back the second card and player update") {
    TempDatabase temp;
    auto db = temp.migrate();
    save(db, player, first, rare);
    auto later = first;
    later.event_at = "2026-08-16T08:59:59Z";
    CHECK_THROWS_AS(save(db, player, later, ultra), DbError);
    CHECK_FALSE(db.in_transaction());
    CHECK(scalar(db, "SELECT count(*) FROM inventory") == 1);
    CHECK(scalar(db, "SELECT count(*) FROM draw_history") == 1);
    auto row = db.prepare("SELECT total_draws, non_ur_streak, updated_at, card_id "
                          "FROM users JOIN inventory USING(user_id) "
                          "JOIN draw_history USING(user_id, card_id)");
    REQUIRE(row.step());
    CHECK(row.column_int64(0) == 1);
    CHECK(row.column_int64(1) == 1);
    CHECK(row.column_text(2) == first.event_at);
    CHECK(row.column_text(3) == rare.id);
}

TEST_CASE("0308 AC2: lock before the single clock read and provisional player creation") {
    using namespace std::chrono;
    TempDatabase temp;
    auto db = temp.migrate();
    auto peer = Database::open(temp.file, OpenMode::ExistingOnly);
    peer.exec("PRAGMA busy_timeout = 0");
    int reads = 0;
    {
        actions::DrawAttempt attempt(db, player, 9, [&] {
            ++reads;
            CHECK(db.in_transaction());
            CHECK_THROWS_AS(peer.probe_writable(), DbError);
            CHECK(scalar(db, "SELECT count(*) FROM users") == 0);
            return sys_days{2026y/August/16} + 9h;
        });
        CHECK(reads == 1);
        CHECK(attempt.transaction.active());
        CHECK_FALSE(attempt.today_id.has_value());
        CHECK_FALSE(attempt.player.last_draw_day.has_value());
        CHECK(attempt.time.draw_day == second.draw_day);
        auto row = db.prepare("SELECT created_at, updated_at FROM users");
        REQUIRE(row.step());
        CHECK(row.column_text(0) == second.event_at);
        CHECK(row.column_text(1) == second.event_at);
        CHECK(scalar(peer, "SELECT count(*) FROM users") == 0);
    }
    CHECK_FALSE(db.in_transaction());
    CHECK(scalar(db, "SELECT count(*) FROM users") == 0);
}

TEST_CASE("0308 AC2 AC3: release the lock for today's result, keep it at the next reset") {
    using namespace std::chrono;
    TempDatabase temp;
    auto db = temp.migrate();
    save(db, player, first, rare);
    save(db, other, second, rare);
    save(db, player, second, ultra);
    const auto changes = scalar(db, "SELECT total_changes()");
    for (int hour : {9, 23}) {
        const auto reset = sys_days{2026y/August/17} + hours{hour};
        int reads = 0;
        actions::DrawAttempt repeat(db, player, hour, [&] {
            return reset - 1s + seconds{reads++};
        });
        CHECK(reads == 1);
        CHECK(repeat.today_id == ultra.id);
        CHECK(repeat.time.draw_day == second.draw_day);
        CHECK(repeat.time.next_draw_at == (hour == 9 ? third.event_at : "2026-08-17T23:00:00Z"));
        CHECK_FALSE(repeat.transaction.active());
        CHECK_FALSE(db.in_transaction());
        CHECK(scalar(db, "SELECT total_changes()") == changes);

        actions::DrawAttempt eligible(db, player, hour, [reset] { return reset; });
        CHECK_FALSE(eligible.today_id.has_value());
        CHECK(eligible.transaction.active());
        CHECK(eligible.time.draw_day == third.draw_day);
        CHECK(eligible.player.last_draw_day == second.draw_day);
        CHECK(eligible.player.total_draws == 2);
    }
}

TEST_CASE("0308 AC5: missing history releases the transaction without drawing again") {
    TempDatabase temp;
    auto db = temp.migrate();
    save(db, player, second, ultra);
    db.exec("DELETE FROM draw_history");
    const auto changes = scalar(db, "SELECT total_changes()");
    CHECK_THROWS_AS(actions::DrawAttempt(db, player, 9, [] {
        using namespace std::chrono;
        return sys_days{2026y/August/16} + 9h;
    }), DbError);
    CHECK_FALSE(db.in_transaction());
    CHECK(scalar(db, "SELECT total_changes()") == changes);
}

TEST_CASE("0309 AC1 AC2 AC3 AC5: validate before sampling, use one time and the pre-draw rate") {
    using namespace std::chrono;
    TempDatabase temp;
    auto db = temp.migrate();
    const auto config = temp.dir / "config";
    const auto series = temp.dir / "cards" / "live";
    fs::create_directory(config);
    fs::create_directories(series);
    fs::copy_file(fs::path(INUDOGE_ENGINE_SOURCE_DIR) / "../config/settings.json",
                  config / "settings.json");
    std::ofstream(config / "pool.json") << R"({"series":{"live":{"active":true}}})";
    nlohmann::json cards = nlohmann::json::array();
    for (const std::string rarity : {"N", "R", "SR", "SSR", "UR", "R"}) {
        const auto id = std::to_string(cards.size() + 1);
        cards.push_back({{"id", id}, {"name", "card" + id}, {"rarity", rarity},
                         {"weight", id == "6" ? 3 : 1}, {"image_path", id + ".png"}});
        std::ofstream(series / (id + ".png")) << "image";
    }
    std::ofstream(series / "cards.json") << nlohmann::json{{"series", "live"}, {"cards", cards}};
    save(db, player, first, rare);
    db.exec("UPDATE users SET total_draws = 49, non_ur_streak = 49");

    int reads = 0;
    auto now = sys_days{2026y/August/16} + 9h;
    const GameClock clock = [&] {
        ++reads;
        CHECK(db.in_transaction());
        return now;
    };
    // 200 misses at 200 bp. Ticket 4000 starts R. Ticket 1 selects the second R.
    // On the next day 399 hits at 400 bp and skips the non-UR roll.
    const std::vector<std::uint64_t> bounds{10000, 9800, 4, 10000, 1};
    const std::vector<std::uint64_t> tickets{200, 4000, 1, 399, 0};
    std::size_t calls = 0;
    auto draw = [&] {
        return actions::draw_for_player(db, temp.dir, player, clock, [&](std::uint64_t bound) {
            CHECK(db.in_transaction());
            CHECK(bound == bounds.at(calls));
            return tickets.at(calls++);
        });
    };
    fs::remove(series / "5.png");
    CHECK_THROWS_WITH_AS(draw(), "CONFIG_ERROR", ContentError);
    CHECK_FALSE(db.in_transaction());
    CHECK(calls == 0);
    std::ofstream(series / "5.png") << "image";

    const auto miss = draw();
    CHECK(reads == 2);
    CHECK(calls == 3);
    CHECK_FALSE(db.in_transaction());
    CHECK(miss.at("card").at("id") == "6");
    CHECK(miss.at("draw").at("ur_rate_bp") == 200);
    CHECK(miss.at("draw").at("next_ur_rate_bp") == 400);
    CHECK(miss.at("stats").at("non_ur_streak") == 50);
    auto history = db.prepare("SELECT draw_day, drawn_at, non_ur_streak_before, ur_rate_bp "
                              "FROM draw_history WHERE card_id = '6'");
    REQUIRE(history.step());
    CHECK(history.column_text(0) == second.draw_day);
    CHECK(history.column_text(1) == second.event_at);
    CHECK(history.column_int64(2) == 49);
    CHECK(history.column_int64(3) == 200);
    CHECK_FALSE(history.step());

    CHECK(draw().at("today_card") == miss.at("card"));
    CHECK(calls == 3);
    now += days{1};
    const auto hit = draw();
    CHECK(reads == 4);
    CHECK(calls == 5);
    CHECK(hit.at("card").at("id") == "5");
    CHECK(hit.at("draw").at("ur_rate_bp") == 400);
    CHECK(hit.at("draw").at("next_ur_rate_bp") == 200);
    CHECK(hit.at("stats").at("non_ur_streak") == 0);
    CHECK(scalar(db, "SELECT ur_rate_bp FROM draw_history WHERE card_id = '5'") == 400);
}

}  // namespace
