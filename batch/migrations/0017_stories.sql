-- 設計: DAT-stories
CREATE TABLE IF NOT EXISTS stories (
  game_id TEXT PRIMARY KEY,
  found_on DATE NOT NULL,
  body TEXT NOT NULL
)
