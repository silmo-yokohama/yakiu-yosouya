-- 設計: DAT-moves
CREATE TABLE IF NOT EXISTS roster_moves (
  move_date DATE NOT NULL,
  team TEXT NOT NULL,
  kind TEXT NOT NULL,
  player_id TEXT NOT NULL,
  name TEXT NOT NULL,
  position TEXT NOT NULL,
  PRIMARY KEY (move_date, team, kind, player_id)
)
