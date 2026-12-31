-- 設計: DAT-games
CREATE TABLE IF NOT EXISTS inning_runs (
  game_id TEXT NOT NULL,
  side TEXT NOT NULL,
  inning INTEGER NOT NULL,
  runs INTEGER NOT NULL,
  PRIMARY KEY (game_id, side, inning)
)
