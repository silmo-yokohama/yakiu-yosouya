-- 設計: DAT-kpts
CREATE TABLE IF NOT EXISTS kpts (
  game_id TEXT PRIMARY KEY,
  game_date DATE NOT NULL,
  written_on DATE NOT NULL,
  body TEXT NOT NULL
)
