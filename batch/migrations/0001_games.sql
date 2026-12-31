-- 設計: DAT-games
CREATE TABLE IF NOT EXISTS games (
  game_id TEXT PRIMARY KEY,
  season INTEGER NOT NULL,
  game_date DATE NOT NULL,
  home TEXT NOT NULL,
  visitor TEXT NOT NULL,
  round_no INTEGER NOT NULL,
  place TEXT NOT NULL,
  start_time TEXT NOT NULL,
  status TEXT NOT NULL,
  competition TEXT,
  ended_on DATE,
  home_runs INTEGER,
  visitor_runs INTEGER
)
