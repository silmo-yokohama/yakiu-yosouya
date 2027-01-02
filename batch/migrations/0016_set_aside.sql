-- 設計: DAT-aside
CREATE TABLE IF NOT EXISTS set_aside (
  entry_id TEXT NOT NULL,
  day DATE NOT NULL,
  body TEXT NOT NULL,
  PRIMARY KEY (entry_id, day)
)
