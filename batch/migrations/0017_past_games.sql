-- 設計: DAT-past
CREATE TABLE IF NOT EXISTS past_games (
  game_id TEXT PRIMARY KEY,
  game_date DATE NOT NULL,
  home TEXT NOT NULL,
  visitor TEXT NOT NULL,
  place TEXT NOT NULL,
  home_runs INTEGER NOT NULL,
  visitor_runs INTEGER NOT NULL,
  winner TEXT NOT NULL,
  loser TEXT NOT NULL
)
