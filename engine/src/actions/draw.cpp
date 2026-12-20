#include "actions.h"
#include "card_repository.h"
#include "draw_attempt.h"
#include "errors.h"
#include "paths.h"
#include "pool.h"
#include "probability.h"
#include "rng.h"

#include <array>

#ifdef INUDOGE_DRAW_TEST
#include "draw_fixture.h"
#endif

namespace inudoge::actions {
namespace {

nlohmann::json card_json(const Card& card) {
    static constexpr std::array rarities{"N", "R", "SR", "SSR", "UR"};
    nlohmann::json result = {
        {"id", card.id}, {"name", card.name}, {"series", card.series},
        {"rarity", rarities.at(static_cast<std::size_t>(card.rarity))},
        {"image_path", card.image_path.string()},
    };
    if (card.display_name) {
        result["display_name"] = *card.display_name;
    }
    return result;
}

}  // namespace

DrawAttempt::DrawAttempt(db::Database& connection, std::string_view user_id, int reset_hour,
                         const GameClock& clock)
    : transaction(connection),
      time(read_game_time(reset_hour, clock)),
      player(db::load_draw_player(connection, user_id, time)) {
    if (player.last_draw_day == time.draw_day) {
        today_id = db::daily_card_id(connection, user_id, time.draw_day);
        transaction.rollback();
    }
}

nlohmann::json draw_for_player(db::Database& connection, const std::filesystem::path& data_dir,
                               std::string_view user_id, const GameClock& clock, UniformInt rng) {
    const auto settings = load_settings(data_dir);
    DrawAttempt attempt(connection, user_id, settings.daily_reset_utc_hour, clock);
    if (attempt.today_id) {
        const auto cards = load_cards(data_dir);
        auto result = failure("ALREADY_DREW_TODAY");
        result["today_card"] = card_json(resolve_card(cards, *attempt.today_id));
        result["next_draw_at"] = attempt.time.next_draw_at;
        return result;
    }

    const auto enabled = load_pool(data_dir);
    const auto cards = load_cards(data_dir);
    check_images(cards, &enabled);
    const auto pool = build_active_pool(cards, enabled, settings);

    const int rate = ur_rate_bp(settings, attempt.player.non_ur_streak);
    if (!rng) {
        rng = make_rng();
    }
    const auto& candidates = pool.at(roll_rarity(settings, rate, rng));
    const auto index = roll_card(candidates.weights, rng);
    const auto& card = resolve_card(cards, candidates.ids.at(index));
    const auto after = db::record_draw(connection, attempt.player, attempt.time, card, rate);
    const int next_rate = ur_rate_bp(settings, after.non_ur_streak);
    attempt.transaction.commit();

    return {
        {"ok", true}, {"user_id", user_id}, {"card", card_json(card)},
        {"draw", {{"is_new", after.is_new}, {"ur_rate_bp", rate}, {"next_ur_rate_bp", next_rate}}},
        {"stats", {{"total_draws", after.total_draws}, {"non_ur_streak", after.non_ur_streak}}},
    };
}

nlohmann::json draw(const Command& command) {
    const auto database = database_path();
    if (!database.error.empty()) {
        return failure(database.error);
    }
    const auto data = data_directory();
    if (!data.error.empty()) {
        return failure(data.error);
    }
    try {
        auto connection = db::Database::open(database.path, db::OpenMode::ExistingOnly);
        if (const auto error = check_player_schema(connection); !error.empty()) {
            return failure(error);
        }
        const auto& user_id = command.fields.at("user_id").get_ref<const std::string&>();
#ifdef INUDOGE_DRAW_TEST
        return draw_for_player(connection, data.path, user_id, fixture::now, fixture::ticket);
#else
        return draw_for_player(connection, data.path, user_id, std::chrono::system_clock::now);
#endif
    } catch (const SettingsError&) {
        return failure("CONFIG_ERROR");
    } catch (const ContentError& error) {
        return failure(error.what());
    } catch (const db::DbError&) {
        return failure("DB_ERROR");
    }
}

}  // namespace inudoge::actions
