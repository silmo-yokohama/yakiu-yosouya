-- 設計: DAT-plays
CREATE TABLE IF NOT EXISTS plate_appearances (
  game_id TEXT NOT NULL,
  side TEXT NOT NULL,
  seq INTEGER NOT NULL,
  inning INTEGER NOT NULL,
  slot INTEGER NOT NULL,
  batter_id TEXT NOT NULL,
  pitcher_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  direction TEXT NOT NULL,
  rbi INTEGER NOT NULL,
  PRIMARY KEY (game_id, side, seq)
)
