#pragma once

// E§5.12, S§4.3: engine-bundled SHA-256 (FIPS 180-4), used only by migration.cpp
// to compute migration checksums. No extra build dependency (E§2.1).

#include <string>
#include <string_view>

namespace inudoge::sha256 {

// SHA-256 of the raw bytes, as 64 lower-case hexadecimal characters without
// any prefix or file name.
std::string hex_digest(std::string_view bytes);

}  // namespace inudoge::sha256
