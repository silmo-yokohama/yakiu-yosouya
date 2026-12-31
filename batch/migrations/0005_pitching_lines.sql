-- 設計: DAT-pitching
CREATE TABLE IF NOT EXISTS pitching_lines (
  game_id TEXT NOT NULL,
  side TEXT NOT NULL,
  line_no INTEGER NOT NULL,
  player_id TEXT NOT NULL,
  name TEXT NOT NULL,
  decision TEXT NOT NULL,
  pitches INTEGER NOT NULL,
  batters INTEGER NOT NULL,
  outs INTEGER NOT NULL,
  hits INTEGER NOT NULL,
  home_runs INTEGER NOT NULL,
  walks INTEGER NOT NULL,
  hit_by_pitch INTEGER NOT NULL,
  strikeouts INTEGER NOT NULL,
  wild_pitches INTEGER NOT NULL,
  balks INTEGER NOT NULL,
  runs INTEGER NOT NULL,
  earned_runs INTEGER NOT NULL,
  PRIMARY KEY (game_id, side, line_no)
)
