-- 設計: DAT-awards
CREATE TABLE IF NOT EXISTS awards (
  season INTEGER NOT NULL,
  player_id TEXT NOT NULL,
  title TEXT NOT NULL,
  details TEXT NOT NULL,
  place INTEGER NOT NULL,
  PRIMARY KEY (season, player_id, title)
)
