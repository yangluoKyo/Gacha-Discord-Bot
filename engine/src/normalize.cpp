#include "normalize.h"

#include <string>

namespace inudoge {

void normalize(Command& command) {
    if (!command.raw.is_object()) {
        return;
    }
    auto& fields = command.fields;
    fields = command.raw;
    for (auto& [name, value] : fields.items()) {
        if (!value.is_string()) {
            continue;
        }
        auto& text = value.get_ref<std::string&>();
        if (text.empty()) {
            value = nullptr;
        } else if (name == "rarity") {
            for (char& c : text) {
                if (c >= 'a' && c <= 'z') {
                    c = static_cast<char>(c - 'a' + 'A');
                }
            }
        }
    }

    if (fields.contains("action") && fields.at("action") == "inventory") {
        fields.emplace("page", 1);
        fields.emplace("page_size", 10);
        fields.emplace("rarity", nullptr);
        fields.emplace("series", nullptr);
        fields.emplace("sort", "obtained");
        fields.emplace("order", "desc");
    }
}

}  // namespace inudoge
