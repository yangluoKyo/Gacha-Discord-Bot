cmake_minimum_required(VERSION 3.16)

project(inudoge_engine LANGUAGES CXX)

# E§2.1: C++20, system SQLite, vendored single-header libraries under third_party/.
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

find_package(SQLite3 REQUIRED)
find_package(Python3 REQUIRED COMPONENTS Interpreter)

# Match the generator's Unicode normalization without a runtime Python dependency.
add_custom_command(
    OUTPUT ${CMAKE_CURRENT_BINARY_DIR}/name_table.inc
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/generate_name_table.py
            ${CMAKE_CURRENT_BINARY_DIR}/name_table.inc
    DEPENDS generate_name_table.py
    VERBATIM
)

# Core static library: every engine source of E§5.1 except main.cpp.
# Later tasks append their source files here.
add_library(inudoge_core STATIC
    src/parser.cpp
    src/normalize.cpp
    src/validator.cpp
    src/actions/paths.cpp
    src/actions/draw.cpp
    src/actions/profile.cpp
    src/actions/inventory.cpp
    src/actions/health.cpp
    src/actions/migrate.cpp
    src/game_time.cpp
    src/card_repository.cpp
    ${CMAKE_CURRENT_BINARY_DIR}/name_table.inc
    src/pool.cpp
    src/probability.cpp
    src/rng.cpp
    src/db.cpp
    src/sha256.cpp
    src/migration.cpp
)
target_compile_features(inudoge_core PUBLIC cxx_std_20)
target_include_directories(inudoge_core
    PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include
    PRIVATE ${CMAKE_CURRENT_BINARY_DIR}
)
target_include_directories(inudoge_core SYSTEM PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/third_party
)
target_link_libraries(inudoge_core PUBLIC SQLite::SQLite3)

# Formal executable; output name matches the installed /opt/inudoge/bin/inudoge-engine.
add_executable(inudoge_engine src/main.cpp)
target_link_libraries(inudoge_engine PRIVATE inudoge_core)
set_target_properties(inudoge_engine PROPERTIES OUTPUT_NAME inudoge-engine)

if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    foreach(target inudoge_core inudoge_engine)
        target_compile_options(${target} PRIVATE -Wall -Wextra -Wpedantic)
    endforeach()
endif()

# E§12.1: repository-level tests/engine_unit/ with its own binary directory, run by CTest.
enable_testing()
add_subdirectory(${CMAKE_CURRENT_SOURCE_DIR}/../tests/engine_unit
                 ${CMAKE_CURRENT_BINARY_DIR}/engine_unit)

option(INUDOGE_TEST_HELPER "Build integration test helpers" OFF)
if(INUDOGE_TEST_HELPER)
    # Temporary fixture preparation until the migrate action is connected (TASK-0406).
    add_executable(prepare_test_db ../tests/engine_integration/prepare_test_db.cpp)
    target_link_libraries(prepare_test_db PRIVATE inudoge_core)

    # E§8.4: only this executable gets the injectable build of draw and db.
    add_executable(draw_test_engine src/main.cpp src/actions/draw.cpp src/db.cpp)
    target_compile_definitions(draw_test_engine PRIVATE INUDOGE_DRAW_TEST)
    target_include_directories(draw_test_engine PRIVATE ../tests/engine_integration)
    target_link_libraries(draw_test_engine PRIVATE inudoge_core)
endif()
