#include "build_info.h"
#include "migration.h"
#include "pool.h"
#include "../../engine/src/actions/health_checks.h"

#include <doctest/doctest.h>
#include <nlohmann/json.hpp>

#include <fstream>
#include <random>

namespace {
using namespace inudoge;
using actions::check_card_refs;
using actions::load_health_cards;
namespace fs = std::filesystem;
using Json = nlohmann::json;

void write(const fs::path& path, const std::string& text) {
    fs::create_directories(path.parent_path());
    std::ofstream out(path, std::ios::binary);
    out << text;
    out.close();
    REQUIRE(out.good());
}

struct HealthFiles {
    fs::path root = fs::temp_directory_path() /
                    ("inudoge_health_" + std::to_string(std::random_device{}()));
    fs::path pool = root / "config/pool.json";

    HealthFiles() {
        REQUIRE(fs::create_directory(root));
        write(pool, R"({"series":{"live":{"active":true},"off":{"active":false}}})");
        series("live", "1", "N");
        series("off", "2", "UR");
        series("removed", "99999999999999999999", "R");
    }

    ~HealthFiles() {
        std::error_code ec;
        fs::remove_all(root, ec);
    }

    void series(const std::string& key, const std::string& id, const std::string& rarity) const {
        const auto dir = root / "cards" / key;
        const Json card = {{"id", id}, {"name", "same"}, {"rarity", rarity},
                           {"weight", 1}, {"image_path", "card.png"}};
        write(dir / "cards.json", Json{{"series", key}, {"cards", {card}}}.dump());
        write(dir / "card.png", "image");
    }

    db::Database database() const {
        const auto file = root / "test.db";
        fs::create_directory(root / "sql");
        fs::copy_file(fs::path(INUDOGE_ENGINE_SOURCE_DIR) / "sql/001_initial.sql",
                      root / "sql/001_initial.sql");
        migration::run(file, root / "sql", db::EXPECTED_SCHEMA_VERSION,
                       {[] { return "2026-08-15T10:00:00Z"; }});
        return db::Database::open(file, db::OpenMode::ExistingCheckOnly);
    }
};

TEST_CASE_FIXTURE(HealthFiles, "0403 AC3: settings, pool references and reachable rarities") {
    write(root / "config/settings.json", R"({
        "daily_reset_utc_hour":9,
        "rarity_rates_bp":{"N":10000,"R":0,"SR":0,"SSR":0,"UR":0},
        "ur_pity":{"start_after_misses":50,"increase_per_miss_bp":200,"max_rate_bp":10000}
    })");
    const auto settings = load_settings(root);
    const auto cards = load_health_cards(root);
    const auto enabled = load_pool(root);
    // UR is reachable only through pity and is present only in an inactive series.
    CHECK_THROWS_WITH_AS(build_active_pool(cards, enabled, settings), "POOL_INVALID", ContentError);
    CHECK_THROWS_WITH_AS(build_active_pool(cards, {}, settings), "POOL_EMPTY", ContentError);
    write(pool, R"({"series":{"live":{"active":true},"off":{"active":true}}})");
    CHECK_NOTHROW(build_active_pool(cards, load_pool(root), settings));
    write(pool, R"({"series":{"unknown":{"active":false}}})");
    CHECK_THROWS_WITH_AS(load_pool(root), "POOL_INVALID", ContentError);
    CHECK_NOTHROW(load_settings(root));
    write(root / "config/settings.json", "{}");
    CHECK_THROWS_WITH_AS(load_settings(root), "CONFIG_ERROR", SettingsError);
    CHECK_NOTHROW(load_health_cards(root));
}

TEST_CASE_FIXTURE(HealthFiles, "0403 AC4: all manifests and images are required") {
    REQUIRE(load_health_cards(root).size() == 3);
    for (const auto* key : {"live", "off", "removed"}) {
        CAPTURE(key);
        const auto image = root / "cards" / key / "card.png";
        REQUIRE(fs::remove(image));
        CHECK_THROWS_WITH_AS(load_health_cards(root), "CONFIG_ERROR", ContentError);
        write(image, "image");
    }
    series("removed", "1", "R");
    CHECK_THROWS_WITH_AS(load_health_cards(root), "CONFIG_ERROR", ContentError);
}

TEST_CASE_FIXTURE(HealthFiles, "0403 AC5: all players, both tables, no pool or snapshot fallback") {
    auto connection = database();
    const auto cards = load_health_cards(root);
    CHECK_NOTHROW(check_card_refs(connection, cards));
    connection.exec(R"(
        INSERT INTO users(user_id, created_at, updated_at) VALUES
            ('123', '2026-08-15T10:00:00Z', '2026-08-15T10:00:00Z'),
            ('456', '2026-08-15T10:00:00Z', '2026-08-15T10:00:00Z');
        INSERT INTO inventory VALUES
            ('123', '1', '2026-08-15T10:00:00Z'),
            ('456', '2', '2026-08-15T10:00:00Z');
        INSERT INTO draw_history(user_id, card_id, card_name, series, rarity, draw_day,
                                 drawn_at, ur_rate_bp, non_ur_streak_before, is_new) VALUES
            ('123', '1', 'same', 'live', 'N', '2026-08-15', '2026-08-15T10:00:00Z', 200, 0, 1),
            ('123', '1', 'same', 'live', 'N', '2026-08-16', '2026-08-16T10:00:00Z', 200, 1, 0),
            ('456', '99999999999999999999', 'same', 'removed', 'R', '2026-08-16',
             '2026-08-16T10:00:00Z', 200, 0, 1);
    )");
    connection.exec("PRAGMA query_only = ON");
    CHECK_NOTHROW(check_card_refs(connection, cards));
    CHECK_FALSE(connection.in_transaction());

    for (const auto* key : {"off", "removed", "live"}) {
        CAPTURE(key);
        const auto dir = root / "cards" / key;
        fs::rename(dir, root / "absent");
        const auto incomplete = load_health_cards(root);
        CHECK_THROWS_WITH_AS(check_card_refs(connection, incomplete), "CARD_NOT_FOUND", ContentError);
        fs::rename(root / "absent", dir);
    }
}

TEST_CASE_FIXTURE(HealthFiles, "0403 AC5: query errors are distinct from missing definitions") {
    auto connection = database();
    connection.exec("DROP TABLE draw_history");
    CHECK_THROWS_AS(check_card_refs(connection, load_health_cards(root)), db::DbError);
}
}  // namespace
