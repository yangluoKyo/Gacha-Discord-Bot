#pragma once

#include "db.h"

#include <filesystem>
#include <string_view>

namespace inudoge::actions {

struct PathCheck {
    std::filesystem::path path;
    std::string_view error;
};

PathCheck database_path();
PathCheck data_directory();
PathCheck migration_directory();
std::string_view check_player_schema(db::Database& connection);
std::string_view check_player_paths();

}  // namespace inudoge::actions
