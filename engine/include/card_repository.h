#pragma once

#include "models.h"

#include <filesystem>
#include <map>
#include <optional>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>

namespace inudoge {

struct ContentError : std::runtime_error {
    using std::runtime_error::runtime_error;
};

struct Card {
    std::string id;
    std::string series;
    std::string name;
    std::optional<std::string> display_name;
    Rarity rarity;
    int weight;
    std::filesystem::path image_path;
};

using CardRepository = std::map<std::string, Card, std::less<>>;
using EnabledSeries = std::set<std::string>;

// Metadata only. Neither a working pool nor readable images are needed for lookups.
CardRepository load_cards(const std::filesystem::path& data_dir);
const Card& resolve_card(const CardRepository& cards, std::string_view id);

// New draws supply the enabled series. Health checks inspect every series.
void check_images(const CardRepository& cards, const EnabledSeries* enabled = nullptr);

}  // namespace inudoge
