-- 設計: DAT-past
CREATE TABLE IF NOT EXISTS pitcher_years (
  season INTEGER NOT NULL,
  team TEXT NOT NULL,
  name TEXT NOT NULL,
  sure BOOLEAN NOT NULL,
  PRIMARY KEY (season, team, name)
)
