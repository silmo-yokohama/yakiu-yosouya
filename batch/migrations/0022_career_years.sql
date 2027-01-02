-- 設計: DAT-careers
CREATE TABLE IF NOT EXISTS career_years (
  player_id TEXT NOT NULL,
  season INTEGER NOT NULL,
  club TEXT NOT NULL,
  PRIMARY KEY (player_id, season, club)
)
