#pragma once

#include "card_repository.h"
#include "db.h"

namespace inudoge::actions {

// E§4.4: health requires readable images even for inactive and unlisted series.
CardRepository load_health_cards(const std::filesystem::path& data_dir);

// Use the checked repository, not the active pool. A missing definition raises
// ContentError("CARD_NOT_FOUND"); a failed query propagates db::DbError.
void check_card_refs(db::Database& connection, const CardRepository& cards);

}  // namespace inudoge::actions
