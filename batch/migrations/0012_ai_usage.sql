-- 設計: DAT-spending
CREATE TABLE IF NOT EXISTS ai_usage (
  entry_id TEXT PRIMARY KEY,
  used_on DATE NOT NULL,
  purpose TEXT NOT NULL,
  model TEXT NOT NULL,
  fresh_tokens INTEGER NOT NULL,
  cache_write_tokens INTEGER NOT NULL,
  cached_tokens INTEGER NOT NULL,
  output_tokens INTEGER NOT NULL,
  cost BIGINT NOT NULL
)
