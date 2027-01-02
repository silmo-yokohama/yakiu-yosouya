-- 設計: DAT-duels
CREATE TABLE IF NOT EXISTS pitcher_years (
  season INTEGER NOT NULL,
  team TEXT NOT NULL,
  name TEXT NOT NULL,
  duels TEXT,
  PRIMARY KEY (season, team, name)
)
