-- 設計: DAT-starters
CREATE TABLE IF NOT EXISTS starters (
  game_id TEXT NOT NULL,
  side TEXT NOT NULL,
  name TEXT NOT NULL,
  player_id TEXT,
  PRIMARY KEY (game_id, side)
)
