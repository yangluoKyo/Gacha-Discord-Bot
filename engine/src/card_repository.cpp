#include "card_repository.h"
#include "content.h"

#include <algorithm>

namespace inudoge {
namespace {

namespace fs = std::filesystem;
using Json = nlohmann::json;

struct UnicodeEntry {
    char32_t code;
    int combining_class;
    char32_t decomposition[4];
};

// Committed table (D8): building the engine never runs Python.
constexpr UnicodeEntry name_table[] = {
#include "name_table.inc"
};

const UnicodeEntry* lookup(char32_t code) {
    const auto it = std::ranges::lower_bound(name_table, code, {}, &UnicodeEntry::code);
    return it != std::end(name_table) && it->code == code ? it : nullptr;
}

// Strict UTF-8 decoding: no overlong forms, surrogates or values above U+10FFFF.
std::u32string decode_utf8(const std::string& text) {
    std::u32string result;
    for (std::size_t i = 0; i < text.size();) {
        const auto lead = static_cast<unsigned char>(text[i]);
        const int extra = lead < 0x80 ? 0 : (lead & 0xE0) == 0xC0 ? 1
                        : (lead & 0xF0) == 0xE0 ? 2 : (lead & 0xF8) == 0xF0 ? 3 : -1;
        if (extra < 0 || text.size() - i <= static_cast<std::size_t>(extra)) {
            throw ContentError("CONFIG_ERROR");
        }
        char32_t code = extra == 0 ? lead : lead & (0x3F >> extra);
        for (int k = 1; k <= extra; ++k) {
            const auto next = static_cast<unsigned char>(text[i + static_cast<std::size_t>(k)]);
            if ((next & 0xC0) != 0x80) {
                throw ContentError("CONFIG_ERROR");
            }
            code = (code << 6) | (next & 0x3F);
        }
        constexpr char32_t minimum[] = {0, 0x80, 0x800, 0x10000};
        if (code < minimum[extra] || code > 0x10FFFF || (code >= 0xD800 && code <= 0xDFFF)) {
            throw ContentError("CONFIG_ERROR");
        }
        result.push_back(code);
        i += static_cast<std::size_t>(extra) + 1;
    }
    return result;
}

// NFC equality is equivalent to NFD equality. Decompose, then stably order marks
// between starters, including marks that crossed a character boundary.
std::u32string name_key(const std::string& name) {
    std::u32string key;
    for (char32_t c : decode_utf8(name)) {
        if (const auto* entry = lookup(c)) {
            for (char32_t part : entry->decomposition) {
                if (!part) break;
                key.push_back(part);
            }
        } else {
            key.push_back(c);
        }
    }
    const auto order = [](char32_t c) {
        const auto* entry = lookup(c);
        return entry ? entry->combining_class : 0;
    };
    auto first = key.begin();
    for (auto i = key.begin(); i != key.end(); ++i) {
        if (order(*i) == 0) {
            if (i - first > 1) {
                std::ranges::stable_sort(first, i, {}, order);
            }
            first = i + 1;
        }
    }
    std::ranges::stable_sort(first, key.end(), {}, order);
    return key;
}

Rarity parse_rarity(const Json& value) {
    if (value == "N") return Rarity::N;
    if (value == "R") return Rarity::R;
    if (value == "SR") return Rarity::SR;
    if (value == "SSR") return Rarity::SSR;
    if (value == "UR") return Rarity::UR;
    throw ContentError("CONFIG_ERROR");
}

fs::path image_path(const fs::path& directory, const std::string& text) {
    const fs::path path(text);
    const auto ext = path.extension();
    const bool drive = text.size() >= 2 && text[1] == ':' &&
                       ((text[0] >= 'a' && text[0] <= 'z') || (text[0] >= 'A' && text[0] <= 'Z'));
    if (path.has_root_path() || drive || text.find("..") != std::string::npos ||
        text.find('\\') != std::string::npos || text.find('\0') != std::string::npos ||
        (ext != ".png" && ext != ".jpg" && ext != ".jpeg")) {
        throw ContentError("CONFIG_ERROR");
    }
    return directory / path;
}

void load_series(CardRepository& result, const fs::path& directory) {
    const auto series = directory.filename().string();
    const auto root = content::read_json(directory / "cards.json", "CONFIG_ERROR");
    if (!content::valid_series(series) || root.at("series") != series ||
        !root.at("cards").is_array()) {
        throw ContentError("CONFIG_ERROR");
    }

    std::set<std::u32string> names;
    for (const auto& item : root.at("cards")) {
        const auto& id = item.at("id").get_ref<const std::string&>();
        const auto& name = item.at("name").get_ref<const std::string&>();
        const auto& weight = item.at("weight");
        if (id.empty() || id.front() == '0' || id.find_first_not_of("0123456789") != std::string::npos ||
            name.empty() || !names.insert(name_key(name)).second ||
            !weight.is_number_unsigned() || weight.get<std::uint64_t>() < 1 ||
            weight.get<std::uint64_t>() > 10000) {
            throw ContentError("CONFIG_ERROR");
        }
        Card card{id, series, name, std::nullopt, parse_rarity(item.at("rarity")),
                  weight.get<int>(), image_path(directory, item.at("image_path").get<std::string>())};
        if (item.contains("display_name")) {
            card.display_name = item.at("display_name").get<std::string>();
        }
        if (!result.emplace(id, std::move(card)).second) {
            throw ContentError("CONFIG_ERROR");
        }
    }
}

}  // namespace

CardRepository load_cards(const std::filesystem::path& data_dir) {
    if (!data_dir.is_absolute()) {
        throw ContentError("CONFIG_ERROR");
    }
    try {
        CardRepository cards;
        for (const auto& entry : fs::directory_iterator(data_dir / "cards")) {
            if (entry.is_directory()) {
                load_series(cards, entry.path());
            }
        }
        return cards;
    } catch (const fs::filesystem_error&) {
        throw ContentError("CONFIG_ERROR");
    } catch (const Json::exception&) {
        throw ContentError("CONFIG_ERROR");
    }
}

const Card& resolve_card(const CardRepository& cards, std::string_view id) {
    const auto it = cards.find(id);
    if (it == cards.end()) {
        throw ContentError("CARD_NOT_FOUND");
    }
    return it->second;
}

void check_images(const CardRepository& cards, const EnabledSeries* enabled) {
    for (const auto& [id, card] : cards) {
        if (!enabled || enabled->contains(card.series)) {
            content::open_file(card.image_path, "CONFIG_ERROR");
        }
    }
}

}  // namespace inudoge
