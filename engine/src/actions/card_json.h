#pragma once

#include "card_repository.h"

#include <nlohmann/json.hpp>

#include <array>

namespace inudoge::actions {

inline const char* rarity_name(Rarity rarity) {
    static constexpr std::array rarities{"N", "R", "SR", "SSR", "UR"};
    return rarities.at(static_cast<std::size_t>(rarity));
}

inline nlohmann::json card_json(const Card& card) {
    nlohmann::json result = {
        {"id", card.id}, {"name", card.name}, {"series", card.series},
        {"rarity", rarity_name(card.rarity)}, {"image_path", card.image_path.string()},
    };
    if (card.display_name) {
        result["display_name"] = *card.display_name;
    }
    return result;
}

}  // namespace inudoge::actions
