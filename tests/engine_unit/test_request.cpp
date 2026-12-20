#include "normalize.h"
#include "parser.h"
#include "validator.h"

#include <doctest/doctest.h>

#include <cstdint>
#include <limits>
#include <string>
#include <string_view>

namespace {
using namespace inudoge;
using Json = nlohmann::json;

Command normalized(std::string_view input) {
    auto command = parse_request(input);
    normalize(command);
    return command;
}

std::string_view result(std::string_view input) {
    return validate(normalized(input)).value_or("OK");
}

Json inventory() {
    return {{"protocol_version", 1}, {"action", "inventory"}, {"user_id", "0123"}};
}

TEST_CASE("AC1: parse the complete UTF-8 object without inserting defaults") {
    for (auto input : {"", "  ", "null", "true", "42", R"("text")", "[]", "{", "{,}",
                       "{} {}", "{}tail", "{\"x\":\"\xff\"}", R"({"x":"\uD800"})"}) {
        CHECK(result(input) == "INVALID_JSON");
    }
    CHECK(result(std::string(R"({"protocol_version":1,"action":"health"})") + '\0' + "{}")
          == "INVALID_JSON");
    const auto cmd = parse_request(R"( {"action":"inventory","user_id":42,"未知":"","x":null}
    )");
    REQUIRE(cmd.raw.is_object());
    CHECK(cmd.raw.size() == 4);
    CHECK(cmd.raw.at("user_id").is_number_integer());
    CHECK(cmd.raw.at("未知") == "");
    CHECK(cmd.raw.at("x").is_null());
    CHECK_FALSE(cmd.raw.contains("page"));
    CHECK_FALSE(cmd.raw.contains("protocol_version"));
    CHECK(cmd.fields.is_null());
}

TEST_CASE("AC2: defaults apply only to absent inventory options") {
    const auto cmd = normalized(inventory().dump());
    CHECK(cmd.raw == inventory());
    CHECK(cmd.fields.at("page") == 1);
    CHECK(cmd.fields.at("page_size") == 10);
    CHECK(cmd.fields.at("sort") == "obtained");
    CHECK(cmd.fields.at("order") == "desc");
    CHECK(cmd.fields.at("rarity").is_null());
    CHECK(cmd.fields.at("series").is_null());
    CHECK_FALSE(validate(cmd).has_value());

    const auto bad = normalized(R"({"action":"inventory","user_id":123,"page":0,
        "page_size":100,"sort":"unknown","order":null,"rarity":"sSr","series":"","extra":""})");
    CHECK(bad.fields.at("user_id").is_number_integer());
    CHECK(bad.fields.at("page") == 0);
    CHECK(bad.fields.at("page_size") == 100);
    CHECK(bad.fields.at("sort") == "unknown");
    CHECK(bad.fields.at("order").is_null());
    CHECK(bad.fields.at("rarity") == "SSR");
    CHECK(bad.raw.at("rarity") == "sSr");
    CHECK(bad.fields.at("series").is_null());
    CHECK(bad.raw.at("series") == "");
    CHECK(bad.fields.at("extra").is_null());
    CHECK(normalized(R"({"action":"draw"})").fields.size() == 1);
}

TEST_CASE("AC3: first error follows protocol priority regardless of field order") {
    CHECK(result(R"({"action":"bad"})") == "INVALID_ARGUMENT");
    for (const auto& version : Json::array({nullptr, true, "1", 1.0, "", {}, Json::object()})) {
        CHECK(result(Json{{"protocol_version", version}, {"action", "bad"}}.dump()) == "INVALID_ARGUMENT");
    }
    for (int v : {-1, 0, 2}) {
        CHECK(result(Json{{"protocol_version", v}, {"action", "draw"}, {"user_id", 1}}.dump())
              == "UNSUPPORTED_PROTOCOL_VERSION");
    }
    CHECK(result(R"({"action":"bad","protocol_version":2})") == "UNSUPPORTED_PROTOCOL_VERSION");
    CHECK(result(R"({"protocol_version":1})") == "INVALID_ACTION");
    for (const auto& action : Json::array({nullptr, false, 1, "", "DRAW", "other", Json::array()})) {
        CHECK(result(Json{{"protocol_version", 1}, {"action", action}, {"user_id", 1}}.dump())
              == "INVALID_ACTION");
    }
    CHECK(result(R"({"extra":0,"user_id":1,"page":0,"action":"inventory","protocol_version":1})")
          == "INVALID_USER_ID");
    CHECK(result(R"({"protocol_version":1,"action":"inventory","page":0,"user_id":1,"extra":0})")
          == "INVALID_USER_ID");
}

TEST_CASE("AC4: player IDs stay decimal strings and each action allows only its fields") {
    for (auto action : {"draw", "profile", "inventory", "health", "migrate"}) {
        CAPTURE(action);
        Json request = {{"protocol_version", 1}, {"action", action}};
        const bool player = request.at("action") != "health" && request.at("action") != "migrate";
        CHECK(result(request.dump()) == (player ? "INVALID_USER_ID" : "OK"));
        for (const auto& id : Json::array({nullptr, false, 123, "", " ", "-1", "1.0", "1\n",
                                           "１２", "1a", std::string("1\0", 2), Json::object()})) {
            request["user_id"] = id;
            CHECK(result(request.dump()) == (player ? "INVALID_USER_ID" : "INVALID_ARGUMENT"));
        }
        request["user_id"] = "00018446744073709551616999";
        CHECK(result(request.dump()) == (player ? "OK" : "INVALID_ARGUMENT"));
        CHECK(normalized(request.dump()).fields.at("user_id") == request.at("user_id"));
        if (!player) {
            request.erase("user_id");
        }
        for (auto key : {"seed", "time", "now", "unknown", "Page"}) {
            request[key] = "";
            CHECK(result(request.dump()) == "INVALID_ARGUMENT");
            request.erase(key);
        }
        const Json options = {{"page", 1}, {"page_size", 10}, {"rarity", "N"},
                              {"series", "s"}, {"sort", "id"}, {"order", "asc"}};
        for (const auto& [key, value] : options.items()) {
            request[key] = value;
            CHECK(result(request.dump()) == (request.at("action") == "inventory" ? "OK" : "INVALID_ARGUMENT"));
            request.erase(key);
        }
    }
}

TEST_CASE("AC5: inventory limits, filters and enums do not require runtime data") {
    auto request = inventory();
    request["page"] = std::numeric_limits<std::uint64_t>::max();
    request["series"] = std::string(32, 'z');
    for (auto size : {1, 50}) {
        request["page_size"] = size;
        for (auto rarity : {"n", "R", "sr", "SsR", "ur"}) {
            request["rarity"] = rarity;
            for (auto sort : {"id", "rarity", "obtained"}) {
                request["sort"] = sort;
                for (auto order : {"asc", "desc"}) {
                    request["order"] = order;
                    CHECK(result(request.dump()) == "OK");
                }
            }
        }
    }
    request["series"] = "a0_-";
    CHECK(result(request.dump()) == "OK");
}

TEST_CASE("AC5: invalid supplied options cannot fall back to defaults") {
    auto reject = [](const char* key, const Json& values) {
        for (const auto& value : values) {
            CAPTURE(key);
            CAPTURE(value.dump());
            auto request = inventory();
            request[key] = value;
            CHECK(result(request.dump()) == "INVALID_ARGUMENT");
        }
    };
    for (auto key : {"page", "page_size", "rarity", "series", "sort", "order"}) {
        reject(key, Json::array({nullptr, "", false, Json::object(), Json::array()}));
    }
    reject("page", {-1, 0, 1.0, "1"});
    reject("page_size", {-1, 0, 51, 100, 10.0, "10", std::numeric_limits<std::uint64_t>::max()});
    reject("rarity", {1, "X", " UR", "SSR "});
    reject("series", {1, "Upper", "../", "a.b", "a\n", "中文", std::string(33, 'z')});
    reject("sort", {1, "unknown", "ID"});
    reject("order", {1, "ASC", "unknown"});
}
}  // namespace
