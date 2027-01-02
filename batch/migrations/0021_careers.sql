-- 設計: DAT-careers
CREATE TABLE IF NOT EXISTS careers (
  player_id TEXT NOT NULL,
  draft TEXT NOT NULL,
  read_on DATE NOT NULL,
  readable BOOLEAN NOT NULL,
  PRIMARY KEY (player_id)
)
