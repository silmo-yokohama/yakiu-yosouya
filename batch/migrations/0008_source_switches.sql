-- 設計: DAT-switches
CREATE TABLE IF NOT EXISTS source_switches (
  source TEXT PRIMARY KEY,
  enabled BOOLEAN NOT NULL
)
