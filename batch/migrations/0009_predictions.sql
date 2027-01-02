-- 設計: DAT-predictions
CREATE TABLE IF NOT EXISTS predictions (
  game_id TEXT PRIMARY KEY,
  game_date DATE NOT NULL,
  published_at TIMESTAMPTZ NOT NULL,
  home_runs INTEGER,
  visitor_runs INTEGER,
  theory TEXT NOT NULL,
  opening TEXT NOT NULL,
  body TEXT NOT NULL
)
