#include "actions.h"
#include "db.h"
#include "errors.h"
#include "game_time.h"
#include "paths.h"
#include "pool.h"
#include "probability.h"

namespace inudoge::actions {
namespace {

nlohmann::json profile_stats(db::Database& connection, std::string_view user_id,
                             const GameSettings& settings) {
    // One snapshot even if a draw commits concurrently. Inventory is already
    // unique per player and card, while history includes repeat draws.
    auto query = connection.prepare(R"(
        SELECT total_draws, non_ur_streak, last_draw_day,
               (SELECT COUNT(*) FROM inventory WHERE user_id = ?1),
               (SELECT COUNT(DISTINCT card_id) FROM draw_history
                WHERE user_id = ?1 AND rarity = 'UR')
        FROM users WHERE user_id = ?1
    )");
    query.bind(1, user_id);
    const bool registered = query.step();
    const auto streak = registered ? query.column_int64(1) : 0;
    const int rate = registered ? ur_rate_bp(settings, streak) : settings.rarity_rates_bp.ur;
    const bool drew_today = registered && !query.column_is_null(2) &&
        query.column_text(2) == read_game_time(settings.daily_reset_utc_hour).draw_day;

    return {
        {"total_draws", registered ? query.column_int64(0) : 0},
        {"unique_cards", registered ? query.column_int64(3) : 0},
        {"unique_ur_cards", registered ? query.column_int64(4) : 0},
        {"non_ur_streak", streak},
        {"current_ur_rate_bp", rate},
        {"drew_today", drew_today},
    };
}

}  // namespace

nlohmann::json profile(const Command& command) {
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
        const auto settings = load_settings(data.path);
        return {
            {"ok", true}, {"user_id", user_id},
            {"stats", profile_stats(connection, user_id, settings)},
        };
    } catch (const SettingsError&) {
        return failure("CONFIG_ERROR");
    } catch (const db::DbError&) {
        return failure("DB_ERROR");
    }
}

}  // namespace inudoge::actions
