// TASK-0204 AC2: engine-bundled SHA-256 (E§5.12, E§12.1, S§4.3).

#include <doctest/doctest.h>

#include <string>

#include "sha256.h"

using inudoge::sha256::hex_digest;

namespace {

bool is_lower_hex_64(const std::string& value) {
    if (value.size() != 64) {
        return false;
    }
    for (char c : value) {
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) {
            return false;
        }
    }
    return true;
}

}  // namespace

TEST_CASE("AC2 SHA-256 matches the FIPS 180-4 vectors (E§12.1)") {
    CHECK(hex_digest("") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
    CHECK(hex_digest("abc") ==
          "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    // 448-bit message: two blocks after padding.
    CHECK(hex_digest("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq") ==
          "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1");
}

TEST_CASE("AC2 SHA-256 padding boundaries match sha256sum (E§12.1)") {
    // Expected values produced with `head -c N /dev/zero | tr '\0' a | sha256sum`.
    CHECK(hex_digest(std::string(55, 'a')) ==
          "9f4390f8d30c2dd92ec9f095b65e2b9ae9b0a925a5258e241c9f1e910f734318");
    CHECK(hex_digest(std::string(56, 'a')) ==
          "b35439a4ac6f0948b6d6f9e3c6af0f5f590ce20f1bde7090ef7970686ec6738a");
    CHECK(hex_digest(std::string(64, 'a')) ==
          "ffe054fe7ae0cb6dc65c3af9b61d5209f439851db43d0ba5997337df154668eb");
    CHECK(hex_digest(std::string(1000000, 'a')) ==
          "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0");
}

TEST_CASE("AC2 SHA-256 output is 64 lower-case hex characters over raw bytes (S§4.3)") {
    for (const std::string& input : {std::string(), std::string("abc"), std::string("\xEF\xBB\xBF"),
                                    std::string("a\r\nb"), std::string("a\0b", 3)}) {
        CHECK(is_lower_hex_64(hex_digest(input)));
    }
    // No normalisation: a BOM, CRLF or an embedded NUL changes the digest.
    CHECK(hex_digest("\xEF\xBB\xBF" "abc") != hex_digest("abc"));
    CHECK(hex_digest("a\r\nb") != hex_digest("a\nb"));
    CHECK(hex_digest(std::string("a\0b", 3)) != hex_digest("a"));
}
