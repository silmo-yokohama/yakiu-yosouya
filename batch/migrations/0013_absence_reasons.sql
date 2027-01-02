-- 設計: DAT-absences
CREATE TABLE IF NOT EXISTS absence_reasons (
  player_id TEXT NOT NULL,
  removed_on DATE NOT NULL,
  found_on DATE NOT NULL,
  fact TEXT NOT NULL,
  links TEXT NOT NULL,
  PRIMARY KEY (player_id, removed_on)
)
