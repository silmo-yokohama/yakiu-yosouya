-- 設計: DAT-batting
CREATE TABLE IF NOT EXISTS batting_lines (
  game_id TEXT NOT NULL,
  side TEXT NOT NULL,
  line_no INTEGER NOT NULL,
  slot INTEGER NOT NULL,
  player_id TEXT NOT NULL,
  name TEXT NOT NULL,
  positions TEXT NOT NULL,
  at_bats INTEGER NOT NULL,
  runs INTEGER NOT NULL,
  hits INTEGER NOT NULL,
  rbi INTEGER NOT NULL,
  steals INTEGER NOT NULL,
  PRIMARY KEY (game_id, side, line_no)
)
