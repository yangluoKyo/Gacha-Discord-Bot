#include "actions.h"
#include "db.h"
#include "errors.h"
#include "health_checks.h"
#include "paths.h"
#include "pool.h"

#include <optional>
#include <string_view>

namespace inudoge::actions {

CardRepository load_health_cards(const std::filesystem::path& data_dir) {
    auto cards = load_cards(data_dir);
    check_images(cards);
    return cards;
}

void check_card_refs(db::Database& connection, const CardRepository& cards) {
    // S§2.4: one snapshot for all players, including history-only references.
    auto refs = connection.prepare(R"(
        SELECT card_id FROM inventory
        UNION
        SELECT card_id FROM draw_history
    )");
    while (refs.step()) {
        resolve_card(cards, refs.column_text(0));
    }
}

nlohmann::json health(const Command&) {
    // E§4.4 defines priority independently of execution order and JSON key order.
    constexpr const char* order[] = {"database", "schema", "migration_dir", "settings",
                                     "pool", "cards", "card_refs", "active_pool"};
    nlohmann::json checks;
    for (const auto key : order) {
        checks[key] = "skipped";
    }
    // Keep failures local so independent checks still run and retain their results.
    const auto check = [&](const char* key, auto run) {
        try {
            checks[key] = run();
        } catch (const db::DbError&) {
            checks[key] = "DB_ERROR";
        } catch (const SettingsError&) {
            checks[key] = "CONFIG_ERROR";
        } catch (const ContentError& error) {
            checks[key] = error.what();
        } catch (...) {
            checks[key] = "INTERNAL_ERROR";
        }
    };

    nlohmann::json version = nullptr;
    std::optional<db::Database> connection;
    check("database", [&]() -> std::string_view {
        const auto database = database_path();
        if (!database.error.empty()) {
            return database.error;
        }
        connection = db::Database::open(database.path, db::OpenMode::ExistingCheckOnly);
        // A failed write probe or non-WAL mode must not hide a readable version.
        const auto current = db::schema_version(*connection);
        version = current;
        if (current < db::EXPECTED_SCHEMA_VERSION) {
            checks["schema"] = "SCHEMA_OUTDATED";
        } else if (current > db::EXPECTED_SCHEMA_VERSION) {
            checks["schema"] = "SCHEMA_TOO_NEW";
        } else {
            checks["schema"] = "ok";
        }
        connection->probe_writable();
        return connection->journal_mode() == "wal" ? "ok" : "DB_ERROR";
    });
    check("migration_dir", [] {
        const auto migrations = migration_directory();
        return migrations.error.empty() ? "ok" : migrations.error;
    });

    std::optional<std::filesystem::path> data_dir;
    GameSettings settings{};
    check("settings", [&]() -> std::string_view {
        const auto data = data_directory();
        if (!data.error.empty()) {
            return data.error;
        }
        data_dir = data.path;
        settings = load_settings(*data_dir);
        return "ok";
    });
    EnabledSeries enabled;
    CardRepository cards;
    if (data_dir) {
        check("pool", [&] {
            enabled = load_pool(*data_dir);
            return "ok";
        });
        check("cards", [&] {
            cards = load_health_cards(*data_dir);
            return "ok";
        });
    }
    if (checks["database"] == "ok" && checks["schema"] == "ok" && checks["cards"] == "ok") {
        check("card_refs", [&] {
            check_card_refs(*connection, cards);
            return "ok";
        });
    }
    if (checks["settings"] == "ok" && checks["pool"] == "ok" && checks["cards"] == "ok") {
        check("active_pool", [&] {
            build_active_pool(cards, enabled, settings);
            return "ok";
        });
    }

    for (const auto key : order) {
        const auto& status = checks.at(key).get_ref<const std::string&>();
        if (status != "ok" && status != "skipped") {
            auto result = failure(status);
            result["checks"] = checks;
            result["schema_version"] = version;
            return result;
        }
    }
    return {{"ok", true}, {"checks", checks}, {"schema_version", version}};
}

}  // namespace inudoge::actions
