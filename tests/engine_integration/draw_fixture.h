#pragma once

// Only draw_test_engine reads these files in the case's private working directory.
#include "db.h"

#include <chrono>
#include <cstdint>
#include <fstream>
#include <stdexcept>
#include <thread>

namespace inudoge::fixture {

inline auto now() {
    std::int64_t seconds;
    if (!(std::ifstream("clock") >> seconds)) {
        throw std::runtime_error("Missing test clock");
    }
    return std::chrono::sys_seconds{std::chrono::seconds{seconds}};
}

inline std::uint64_t ticket(std::uint64_t bound) {
    static std::ifstream rolls("rolls");
    std::uint64_t expected, value;
    if (!(rolls >> expected >> value) || expected != bound || value >= bound) {
        throw std::runtime_error("Unexpected random draw");
    }
    return value;
}

// Signal actual contention rather than guessing when a child has reached BEGIN.
inline int on_busy(void*, int retries) {
    if (retries == 0) {
        std::ofstream("waiting").put('1');
    }
    constexpr int delay_ms = 5;
    if (retries >= db::kBusyTimeoutMs / delay_ms) {
        return 0;
    }
    std::this_thread::sleep_for(std::chrono::milliseconds{delay_ms});
    return 1;
}

}  // namespace inudoge::fixture
