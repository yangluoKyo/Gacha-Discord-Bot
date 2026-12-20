#include "card_repository.h"
#include "errors.h"
#include "pool.h"
#include "probability.h"
#include "rng.h"

#include <doctest/doctest.h>

#include <algorithm>
#include <fstream>
#include <limits>
#include <random>
#ifndef _WIN32
#include <unistd.h>
#endif

namespace {
using namespace inudoge;
namespace fs = std::filesystem;
using Json = nlohmann::json;

const GameSettings only_n{9, {10000, 0, 0, 0, 0}, {50, 200, 0}};

Json card(std::string id, std::string name, std::string rarity = "N", int weight = 1) {
    return {{"id", id}, {"name", name}, {"rarity", rarity}, {"weight", weight},
            {"image_path", "[" + rarity + "]" + name + ".png"}};
}

void write(const fs::path& path, const std::string& text) {
    fs::create_directories(path.parent_path());
    std::ofstream output(path, std::ios::binary);
    output << text;
    output.close();
    REQUIRE(output.good());
}

struct Files {
    fs::path dir = fs::temp_directory_path() /
                   ("inudoge_cards_" + std::to_string(std::random_device{}()));
    fs::path root = dir / "cards";
    fs::path pool = dir / "config" / "pool.json";

    Files() { REQUIRE(fs::create_directory(dir)); }
    ~Files() {
        std::error_code ec;
        fs::remove_all(dir, ec);
    }

    void series(const std::string& key, const Json::array_t& cards) const {
        write(root / key / "cards.json", Json{{"series", key}, {"cards", cards}}.dump());
    }

    void configure(const Json& entries) const {
        write(pool, Json{{"series", entries}}.dump());
    }

    void reject(const Json& item) const {
        CAPTURE(item.dump());
        series("a", {item});
        CHECK_THROWS_WITH_AS(load_cards(dir), "CONFIG_ERROR", ContentError);
    }
};

TEST_CASE_FIXTURE(Files, "0306 AC1: full repository works independently of the pool and images") {
    write(root / "issued_series.json", R"({"series":["a","b","c"]})");
    write(pool, "{");
    const std::string big = "184467440737095516160";
    auto displayed = card(big, "same", "SSR", 10000);
    displayed["display_name"] = "展示名";
    series("a", {displayed});
    series("b", {card("2", "same", "UR")});
    series("c", {card("3", "same", "SR")});
    const auto cards = load_cards(dir);
    REQUIRE(cards.size() == 3);
    const auto& found = resolve_card(cards, big);
    CHECK(found.id == big);
    CHECK(found.series == "a");
    CHECK(found.name == "same");
    CHECK(found.display_name == "展示名");
    CHECK(found.rarity == Rarity::SSR);
    CHECK(found.weight == 10000);
    CHECK(found.image_path == root / "a" / "[SSR]same.png");
    CHECK_FALSE(resolve_card(cards, "2").display_name.has_value());
    CHECK(resolve_card(cards, "3").weight == 1);
    CHECK_THROWS_WITH_AS(resolve_card(cards, "1"), "CARD_NOT_FOUND", ContentError);
    for (const auto code : {"CARD_NOT_FOUND", "POOL_EMPTY", "POOL_INVALID", "CONFIG_ERROR"}) {
        CHECK(failure(code).at("error_code") == code);
    }
}

TEST_CASE_FIXTURE(Files, "0306 AC2: invalid manifests fail even for unlisted series") {
    CHECK_THROWS_WITH_AS(load_cards(dir), "CONFIG_ERROR", ContentError);
    CHECK_THROWS_WITH_AS(load_cards("."), "CONFIG_ERROR", ContentError);
    series("a", {card("1", "a")});
    configure({{"a", {{"active", true}}}});
    const auto file = root / "b" / "cards.json";
    fs::create_directory(file.parent_path());
    CHECK_THROWS_WITH_AS(load_cards(dir), "CONFIG_ERROR", ContentError);
    for (const auto* text : {"", "{", "null", "[]", "{}", R"({"series":"a","cards":[]})",
                             R"({"series":"b","cards":{}})", R"({"series":"b"})",
                             R"({"cards":[]})", R"({"series":"b","cards":[null]})"}) {
        write(file, text);
        CHECK_THROWS_WITH_AS(load_cards(dir), "CONFIG_ERROR", ContentError);
    }
    write(file, std::string(R"({"series":"b","cards":[]})") + '\0' + "x");
    CHECK_THROWS_WITH_AS(load_cards(dir), "CONFIG_ERROR", ContentError);
    series("b", {card("1", "other")});
    CHECK_THROWS_WITH_AS(load_cards(dir), "CONFIG_ERROR", ContentError);
    series("b", {card("2", "b"), card("2", "c")});
    CHECK_THROWS_WITH_AS(load_cards(dir), "CONFIG_ERROR", ContentError);
}

TEST_CASE_FIXTURE(Files, "0306 AC2: required fields, exact types, decimals and integer bounds") {
    const auto valid = card("1", "a");
    for (const auto& field : valid.items()) {
        auto bad = valid;
        bad.erase(field.key());
        reject(bad);
        bad[field.key()] = nullptr;
        reject(bad);
    }
    for (const auto& id : Json::array({"", "0", "01", "-1", "+1", "1.0", "1\n", "９", 1, true})) {
        auto bad = valid;
        bad["id"] = id;
        reject(bad);
    }
    for (const auto& weight : Json::array({0, -1, 10001, 1.0, 1.5, "1", true, 4294967297ULL,
                                           std::numeric_limits<std::uint64_t>::max()})) {
        auto bad = valid;
        bad["weight"] = weight;
        reject(bad);
    }
    for (const auto* rarity : {"n", "Sr", "U", "UR ", ""}) {
        reject(card("1", "a", rarity));
    }
    reject(card("1", ""));
    for (const auto& value : Json::array({nullptr, 1, true, Json::array()})) {
        auto bad = valid;
        bad["display_name"] = value;
        reject(bad);
    }
}

TEST_CASE_FIXTURE(Files, "0306 AC2: canonical name equality spans rarities, preserves originals") {
    for (const auto& [first, second] : std::vector<std::pair<std::string, std::string>>{
             {"same", "same"}, {"é", "e\u0301"}, {"한", "\u1112\u1161\u11ab"},
             {"a\u0315\u0300", "à\u0315"}}) {
        auto other = card("2", second, "UR");
        other["display_name"] = "different";
        series("a", {card("1", first), other});
        CHECK_THROWS_WITH_AS(load_cards(dir), "CONFIG_ERROR", ContentError);
    }
    series("a", {card("1", "e\u0301"), card("2", "E\u0301"), card("3", "ｅ\u0301")});
    const auto cards = load_cards(dir);
    CHECK(resolve_card(cards, "1").name == "e\u0301");
}

TEST_CASE_FIXTURE(Files, "0306 AC2 AC4: series identifier boundaries and error categories") {
    for (const std::string key : {"a", "123456789012345678901234567890_-"}) {
        series(key, {card(key.size() == 1 ? "1" : "2", "a")});
        configure({{key, {{"active", true}}}});
        CHECK(load_pool(dir).contains(key));
        CHECK_NOTHROW(load_cards(dir));
    }
    for (const std::string key : {"", "Bad", "x.y", "a/b", "中文", "123456789012345678901234567890123"}) {
        configure({{key, {{"active", false}}}});
        CHECK_THROWS_WITH_AS(load_pool(dir), "POOL_INVALID", ContentError);
        if (!key.empty() && key != "a/b") {
            series(key, {});
            CHECK_THROWS_WITH_AS(load_cards(dir), "CONFIG_ERROR", ContentError);
            fs::remove(root / key / "cards.json");
            fs::remove(root / key);
        }
    }
}

TEST_CASE_FIXTURE(Files, "0306 AC3: image paths are checked without opening images") {
    auto item = card("1", "a");
    for (const auto* path : {"a.png", "sub/b.jpg", "原图.jpeg", "[N]part:one.png"}) {
        item["image_path"] = path;
        series("a", {item});
        const auto cards = load_cards(dir);
        CHECK(resolve_card(cards, "1").image_path == root / "a" / path);
    }
    for (const auto* path : {"", "/a.jpg", "../a.png", "a/../b.jpeg", "a..b.png", "..\\a.png",
                             "C:/a.png", "C:\\a.png", "\\\\host\\a.jpg", "a.JPG", "a.JpEg", "a.gif",
                             "a.png/", "a.png.exe", "noext"}) {
        item["image_path"] = path;
        reject(item);
    }
    item["image_path"] = std::string("a") + '\0' + ".jpg";
    reject(item);
}

TEST_CASE_FIXTURE(Files, "0306 AC4: validate pool structure and every reference separately") {
    CHECK_THROWS_WITH_AS(load_pool(dir), "POOL_INVALID", ContentError);
    CHECK_THROWS_WITH_AS(load_pool("."), "POOL_INVALID", ContentError);
    series("a", {card("1", "a")});
    for (const auto* text : {"", "{", "[]", "{}", R"({"series":[]})", R"({"series":{"a":null}})",
                             R"({"series":{"a":{}}})", R"({"series":{"a":{"active":1}}})",
                             R"({"series":{"a":{"active":"true"}}})"}) {
        write(pool, text);
        CHECK_THROWS_WITH_AS(load_pool(dir), "POOL_INVALID", ContentError);
    }
    write(pool, std::string(R"({"series":{}})") + '\0' + "junk");
    CHECK_THROWS_WITH_AS(load_pool(dir), "POOL_INVALID", ContentError);
    const auto file = root / "b" / "cards.json";
    for (bool active : {false, true}) {
        configure({{"a", {{"active", true}}}, {"b", {{"active", active}}}});
        CHECK_THROWS_WITH_AS(load_pool(dir), "POOL_INVALID", ContentError);
        fs::create_directory(file.parent_path());
        CHECK_THROWS_WITH_AS(load_pool(dir), "POOL_INVALID", ContentError);
        fs::create_directory(file);
        CHECK_THROWS_WITH_AS(load_pool(dir), "POOL_INVALID", ContentError);
        fs::remove(file);
        write(file, "{");
        CHECK_NOTHROW(load_pool(dir));
        CHECK_THROWS_WITH_AS(load_cards(dir), "CONFIG_ERROR", ContentError);
#ifndef _WIN32
        if (geteuid() != 0) {
            fs::permissions(file, fs::perms::none);
            CHECK_THROWS_WITH_AS(load_pool(dir), "POOL_INVALID", ContentError);
            CHECK_THROWS_WITH_AS(load_cards(dir), "CONFIG_ERROR", ContentError);
        }
#endif
        fs::remove(file);
        fs::remove(file.parent_path());
    }
}

TEST_CASE_FIXTURE(Files, "0306 AC5: merge enabled cards in stable order across series and reruns") {
    series("z", {card("3", "c", "N", 3), card("1", "a"), card("4", "d", "R")});
    series("a", {card("2", "b")});
    series("other", {card("5", "e")});
    const auto cards = load_cards(dir);
    for (bool active : {true, false, true}) {
        configure({{"a", {{"active", active}}}, {"z", {{"active", true}}}});
        const auto groups = build_active_pool(cards, load_pool(dir), only_n);
        const auto& n = groups.at(Rarity::N);
        CHECK(groups.at(Rarity::R).ids == std::vector<std::string>{"4"});
        CHECK(resolve_card(cards, "2").series == "a");
        CHECK(resolve_card(cards, "5").series == "other");
        if (!active) {
            CHECK(n.ids == std::vector<std::string>{"1", "3"});
            continue;
        }
        CHECK(n.ids == std::vector<std::string>{"1", "2", "3"});
        CHECK(n.weights == std::vector<int>{1, 1, 3});
        for (unsigned ticket = 0; ticket < 5; ++ticket) {
            const auto index = roll_card(n.weights, [&](auto bound) {
                CHECK(bound == 5);
                return ticket;
            });
            CHECK(n.ids.at(index) == std::to_string(std::min(ticket + 1, 3U)));
        }
    }
}

TEST_CASE_FIXTURE(Files, "0306 AC6: empty, unreachable and missing reachable rarities") {
    series("a", {card("1", "a")});
    series("b", {card("2", "b", "UR")});
    series("empty", {});
    const auto cards = load_cards(dir);
    for (const auto& entries : {Json::object(), Json{{"a", {{"active", false}}}},
                                Json{{"empty", {{"active", true}}}}}) {
        configure(entries);
        CHECK_THROWS_WITH_AS(build_active_pool(cards, load_pool(dir), only_n), "POOL_EMPTY", ContentError);
    }
    auto pity = only_n;
    pity.ur_pity.max_rate_bp = 10000;
    CHECK(ur_rate_bp(pity, 0) == 0);
    CHECK_NOTHROW(build_active_pool(cards, {"a"}, only_n));
    CHECK_THROWS_WITH_AS(build_active_pool(cards, {"a"}, pity), "POOL_INVALID", ContentError);
    // With zero base UR, the 50th 200-bp increment is at 99 misses.
    CHECK(ur_rate_bp(pity, 98) == 9800);
    CHECK(ur_rate_bp(pity, 99) == 10000);
    CHECK_THROWS_WITH_AS(build_active_pool(cards, {"b"}, pity), "POOL_INVALID", ContentError);
    CHECK_NOTHROW(build_active_pool(cards, {"a", "b"}, pity));
    const GameSettings defaults{9, {4000, 3600, 1800, 400, 200}, {50, 200, 10000}};
    const Json::array_t all = {card("1", "n"), card("3", "r", "R"), card("4", "sr", "SR"),
                               card("5", "ssr", "SSR"), card("6", "ur", "UR")};
    series("a", all);
    CHECK_NOTHROW(build_active_pool(load_cards(dir), {"a"}, defaults));
    for (std::size_t i = 0; i < all.size(); ++i) {
        auto missing = all;
        missing.erase(missing.begin() + i);
        series("a", missing);
        CHECK_THROWS_WITH_AS(build_active_pool(load_cards(dir), {"a"}, defaults), "POOL_INVALID", ContentError);
    }
}

TEST_CASE_FIXTURE(Files, "0306 AC7: new draws check every enabled image, health checks all") {
    series("a", {card("1", "one"), card("2", "two", "UR")});
    series("b", {card("3", "off")});
    series("c", {card("4", "unlisted")});
    configure({{"a", {{"active", true}}}, {"b", {{"active", false}}}});
    const auto enabled = load_pool(dir);
    const auto cards = load_cards(dir);
    write(cards.at("1").image_path, "image");
    CHECK_THROWS_WITH_AS(check_images(cards, &enabled), "CONFIG_ERROR", ContentError);
    const auto image = cards.at("2").image_path;
    fs::create_directory(image);
    CHECK_THROWS_WITH_AS(check_images(cards, &enabled), "CONFIG_ERROR", ContentError);
    fs::remove(image);
    write(image, "image");
#ifndef _WIN32
    if (geteuid() != 0) {
        fs::permissions(image, fs::perms::none);
        CHECK_THROWS_WITH_AS(check_images(cards, &enabled), "CONFIG_ERROR", ContentError);
        fs::permissions(image, fs::perms::owner_read);
    }
#endif
    CHECK_NOTHROW(check_images(cards, &enabled));
    CHECK_THROWS_WITH_AS(check_images(cards), "CONFIG_ERROR", ContentError);
    write(cards.at("3").image_path, "image");
    CHECK_THROWS_WITH_AS(check_images(cards), "CONFIG_ERROR", ContentError);
    write(cards.at("4").image_path, "image");
    CHECK_NOTHROW(check_images(cards));
}

}  // namespace
