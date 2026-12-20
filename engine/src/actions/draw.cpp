#include "actions.h"
#include "card_repository.h"
#include "draw_attempt.h"
#include "errors.h"
#include "paths.h"
#include "pool.h"

#include <array>
#include <stdexcept>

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
        const auto settings = load_settings(data.path);
        const auto& user_id = command.fields.at("user_id").get_ref<const std::string&>();
        DrawAttempt attempt(connection, user_id, settings.daily_reset_utc_hour);
        if (attempt.today_id) {
            const auto cards = load_cards(data.path);
            auto result = failure("ALREADY_DREW_TODAY");
            result["today_card"] = card_json(resolve_card(cards, *attempt.today_id));
            result["next_draw_at"] = attempt.time.next_draw_at;
            return result;
        }

        // TASK-0309 continues here in the same transaction, using attempt.time.
        throw std::logic_error("new draw pending TASK-0309");
    } catch (const SettingsError&) {
        return failure("CONFIG_ERROR");
    } catch (const ContentError& error) {
        return failure(error.what());
    } catch (const db::DbError&) {
        return failure("DB_ERROR");
    }
}

}  // namespace inudoge::actions
