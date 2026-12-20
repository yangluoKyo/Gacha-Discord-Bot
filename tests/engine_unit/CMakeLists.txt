# E§12.1: doctest unit tests. Links inudoge_core, never the formal main.cpp.
add_executable(inudoge_engine_tests
    test_main.cpp
    test_build_system.cpp
    test_request.cpp
    test_game_time.cpp
    test_settings.cpp
    test_card_pool.cpp
    test_probability.cpp
    test_rng.cpp
    test_distribution.cpp
    test_db.cpp
    test_draw_db.cpp
    test_health_checks.cpp
    test_db_header.cpp
    test_sha256.cpp
    test_migration.cpp
)
target_link_libraries(inudoge_engine_tests PRIVATE inudoge_core)

# Build facts checked by test_build_system.cpp (TASK-0201).
file(GENERATE
    OUTPUT ${CMAKE_CURRENT_BINARY_DIR}/generated/build_info.h
    CONTENT "#pragma once
#define INUDOGE_CORE_TYPE R\"inudoge($<TARGET_PROPERTY:inudoge_core,TYPE>)inudoge\"
#define INUDOGE_CORE_SOURCES R\"inudoge($<TARGET_PROPERTY:inudoge_core,SOURCES>)inudoge\"
#define INUDOGE_CORE_LINK_LIBRARIES R\"inudoge($<TARGET_PROPERTY:inudoge_core,LINK_LIBRARIES>)inudoge\"
#define INUDOGE_ENGINE_TYPE R\"inudoge($<TARGET_PROPERTY:inudoge_engine,TYPE>)inudoge\"
#define INUDOGE_ENGINE_SOURCES R\"inudoge($<TARGET_PROPERTY:inudoge_engine,SOURCES>)inudoge\"
#define INUDOGE_ENGINE_LINK_LIBRARIES R\"inudoge($<TARGET_PROPERTY:inudoge_engine,LINK_LIBRARIES>)inudoge\"
#define INUDOGE_ENGINE_FILE_NAME R\"inudoge($<TARGET_FILE_NAME:inudoge_engine>)inudoge\"
#define INUDOGE_EXECUTABLE_SUFFIX R\"inudoge(${CMAKE_EXECUTABLE_SUFFIX})inudoge\"
#define INUDOGE_TESTS_SOURCES R\"inudoge($<TARGET_PROPERTY:inudoge_engine_tests,SOURCES>)inudoge\"
#define INUDOGE_TESTS_BINARY_DIR R\"inudoge(${CMAKE_CURRENT_BINARY_DIR})inudoge\"
#define INUDOGE_ROOT_BINARY_DIR R\"inudoge(${CMAKE_BINARY_DIR})inudoge\"
#define INUDOGE_ENGINE_SOURCE_DIR R\"inudoge(${PROJECT_SOURCE_DIR})inudoge\"
"
)
target_include_directories(inudoge_engine_tests PRIVATE ${CMAKE_CURRENT_BINARY_DIR}/generated)

if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(inudoge_engine_tests PRIVATE -Wall -Wextra -Wpedantic)
endif()

add_test(NAME inudoge_engine_tests COMMAND inudoge_engine_tests)
