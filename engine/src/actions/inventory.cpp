#include "actions.h"
#include "card_json.h"
#include "card_repository.h"
#include "db.h"
#include "errors.h"
#include "paths.h"

#include <algorithm>
#include <compare>
#include <filesystem>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace inudoge::actions {
namespace {

using Json = nlohmann::json;

struct Item {
    std::string id;
    std::string obtained;
    const Card* card = nullptr;
};

std::vector<Item> read_inventory(db::Database& connection, std::string_view user_id) {
    auto rows = connection.prepare(
        "SELECT card_id, first_obtained_at FROM inventory WHERE user_id = ?");
    rows.bind(1, user_id);
    std::vector<Item> items;
    while (rows.step()) {
        items.push_back({rows.column_text(0), rows.column_text(1)});
    }
    return items;
}

std::strong_ordering compare_id(std::string_view a, std::string_view b) {
    // Validated decimal IDs have no leading zeros and need not fit in 64 bits.
    return a.size() == b.size() ? a <=> b : a.size() <=> b.size();
}

void sort_items(std::vector<Item>& items, std::string_view sort, bool descending) {
    std::ranges::sort(items, [=](const Item& a, const Item& b) {
        const auto primary = sort == "rarity" ? a.card->rarity <=> b.card->rarity
                           : sort == "obtained" ? a.obtained <=> b.obtained
                           : compare_id(a.id, b.id);
        if (primary == 0) {
            return compare_id(a.id, b.id) < 0;
        }
        return descending ? primary > 0 : primary < 0;
    });
}

Json query_inventory(db::Database& connection, const std::filesystem::path& data_dir,
                     const Json& fields) {
    const auto& user_id = fields.at("user_id").get_ref<const std::string&>();
    auto items = read_inventory(connection, user_id);
    const auto cards = load_cards(data_dir);
    // Resolve all references before a filter or page can hide a missing card.
    for (auto& item : items) {
        item.card = &resolve_card(cards, item.id);
    }
    const auto& series = fields.at("series");
    const auto& rarity = fields.at("rarity");
    std::erase_if(items, [&](const Item& item) {
        return (!series.is_null() && series != item.card->series) ||
               (!rarity.is_null() && rarity != rarity_name(item.card->rarity));
    });
    sort_items(items, fields.at("sort").get_ref<const std::string&>(), fields.at("order") == "desc");

    const auto size = fields.at("page_size").get<std::size_t>();
    const auto pages = items.empty() ? 0 : 1 + (items.size() - 1) / size;
    const auto page = items.empty() ? 1 : fields.at("page").get<Json::number_unsigned_t>();
    if (!items.empty() && page > pages) {
        return failure("PAGE_OUT_OF_RANGE");
    }
    const auto start = (static_cast<std::size_t>(page) - 1) * size;
    const auto end = std::min(start + size, items.size());
    auto result = Json::array();
    for (auto i = start; i < end; ++i) {
        auto card = card_json(*items[i].card);
        card["first_obtained_at"] = items[i].obtained;
        result.push_back(std::move(card));
    }
    return {
        {"ok", true}, {"user_id", user_id}, {"page", page}, {"page_size", size},
        {"total_items", items.size()}, {"total_pages", pages}, {"cards", std::move(result)},
    };
}

}  // namespace

nlohmann::json inventory(const Command& command) {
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
        return query_inventory(connection, data.path, command.fields);
    } catch (const ContentError& error) {
        return failure(error.what());
    } catch (const db::DbError&) {
        return failure("DB_ERROR");
    }
}

}  // namespace inudoge::actions
