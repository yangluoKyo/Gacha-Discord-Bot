#pragma once

#include "card_repository.h"

#include <nlohmann/json.hpp>

#include <algorithm>
#include <fstream>

namespace inudoge::content {

inline bool valid_series(std::string_view text) {
    return !text.empty() && text.size() <= 32 && std::ranges::all_of(text, [](char c) {
        return (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '-';
    });
}

inline std::ifstream open_file(const std::filesystem::path& path, const char* code) {
    std::error_code ec;
    if (!path.is_absolute() || !std::filesystem::is_regular_file(path, ec)) {
        throw ContentError(code);
    }
    std::ifstream file(path, std::ios::binary);
    if (!file) {
        throw ContentError(code);
    }
    // Probe readability without consuming input. Empty files are readable;
    // their JSON syntax (if applicable) is checked by the owning loader.
    file.peek();
    if (file.bad()) {
        throw ContentError(code);
    }
    return file;
}

inline nlohmann::json read_json(const std::filesystem::path& path, const char* code) {
    auto file = open_file(path, code);
    std::string input;
    // The JSON lexer would accept a valid prefix before a literal NUL.
    if (!std::getline(file, input, '\0') || !file.eof()) {
        throw ContentError(code);
    }
    return nlohmann::json::parse(input);
}

}  // namespace inudoge::content
