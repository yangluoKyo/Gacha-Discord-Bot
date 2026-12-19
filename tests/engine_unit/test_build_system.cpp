// TASK-0201: build targets and include paths required by E§2.1, E§5.1 and E§12.1.
#include <doctest/doctest.h>
#include <nlohmann/json.hpp>
#include <sqlite3.h>

#include <string>
#include <string_view>
#include <vector>

#include "build_info.h"

namespace {

std::vector<std::string> split_list(std::string_view list) {
    std::vector<std::string> items;
    std::size_t start = 0;
    while (start <= list.size()) {
        const std::size_t end = list.find(';', start);
        const std::size_t stop = end == std::string_view::npos ? list.size() : end;
        if (stop > start) {
            items.emplace_back(list.substr(start, stop - start));
        }
        if (end == std::string_view::npos) {
            break;
        }
        start = end + 1;
    }
    return items;
}

bool ends_with_file(std::string_view path, std::string_view file) {
    if (path.size() < file.size() || path.substr(path.size() - file.size()) != file) {
        return false;
    }
    if (path.size() == file.size()) {
        return true;
    }
    const char before = path[path.size() - file.size() - 1];
    return before == '/' || before == '\\';
}

bool contains_file(std::string_view list, std::string_view file) {
    for (const auto& item : split_list(list)) {
        if (ends_with_file(item, file)) {
            return true;
        }
    }
    return false;
}

bool contains_item(std::string_view list, std::string_view value) {
    for (const auto& item : split_list(list)) {
        if (item == value) {
            return true;
        }
    }
    return false;
}

}  // namespace

TEST_CASE("AC1: targets compile as C++20") {
    // cxx_std_20 is a PUBLIC feature of inudoge_core, so consumers inherit it.
    CHECK(__cplusplus >= 202002L);
}

TEST_CASE("AC2: inudoge_core is a static library without main.cpp, linked to system SQLite") {
    CHECK(std::string_view(INUDOGE_CORE_TYPE) == "STATIC_LIBRARY");
    CHECK_FALSE(split_list(INUDOGE_CORE_SOURCES).empty());
    CHECK_FALSE(contains_file(INUDOGE_CORE_SOURCES, "main.cpp"));
    CHECK(contains_item(INUDOGE_CORE_LINK_LIBRARIES, "SQLite::SQLite3"));
    // Link check only: resolving a symbol from the system library, no database is opened.
    CHECK(sqlite3_libversion_number() > 0);
}

TEST_CASE("AC3: inudoge_engine builds main.cpp, links inudoge_core and outputs inudoge-engine") {
    CHECK(std::string_view(INUDOGE_ENGINE_TYPE) == "EXECUTABLE");
    CHECK(split_list(INUDOGE_ENGINE_SOURCES).size() == 1);
    CHECK(contains_file(INUDOGE_ENGINE_SOURCES, "main.cpp"));
    CHECK(contains_item(INUDOGE_ENGINE_LINK_LIBRARIES, "inudoge_core"));
    CHECK(std::string(INUDOGE_ENGINE_FILE_NAME) == std::string("inudoge-engine") + INUDOGE_EXECUTABLE_SUFFIX);
}

TEST_CASE("AC4: inudoge_engine_tests uses its own binary directory and excludes main.cpp") {
    CHECK_FALSE(contains_file(INUDOGE_TESTS_SOURCES, "main.cpp"));
    const std::string tests_dir = INUDOGE_TESTS_BINARY_DIR;
    const std::string root_dir = INUDOGE_ROOT_BINARY_DIR;
    CHECK(tests_dir == root_dir + "/engine_unit");
}

TEST_CASE("AC5: nlohmann/json.hpp resolves from engine/third_party") {
    const auto value = nlohmann::json::parse(R"({"protocol_version":1})");
    CHECK(value.at("protocol_version").get<int>() == 1);
}
