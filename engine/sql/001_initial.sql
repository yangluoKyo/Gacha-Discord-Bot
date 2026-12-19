CREATE TABLE IF NOT EXISTS users (
    user_id        TEXT PRIMARY KEY,
    total_draws    INTEGER NOT NULL DEFAULT 0 CHECK (total_draws >= 0),
    non_ur_streak  INTEGER NOT NULL DEFAULT 0 CHECK (non_ur_streak >= 0),
    last_draw_day  TEXT,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS inventory (
    user_id            TEXT NOT NULL,
    card_id            TEXT NOT NULL,
    first_obtained_at  TEXT NOT NULL,
    PRIMARY KEY (user_id, card_id),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS draw_history (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id               TEXT NOT NULL,
    card_id               TEXT NOT NULL,
    card_name             TEXT NOT NULL,
    series                TEXT NOT NULL,
    rarity                TEXT NOT NULL,
    draw_day              TEXT NOT NULL,
    drawn_at              TEXT NOT NULL,
    ur_rate_bp            INTEGER NOT NULL CHECK (ur_rate_bp BETWEEN 0 AND 10000),
    non_ur_streak_before  INTEGER NOT NULL CHECK (non_ur_streak_before >= 0),
    is_new                INTEGER NOT NULL CHECK (is_new IN (0, 1)),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_draw_history_user_time
ON draw_history(user_id, drawn_at DESC);

CREATE UNIQUE INDEX IF NOT EXISTS idx_draw_history_user_day
ON draw_history(user_id, draw_day);
