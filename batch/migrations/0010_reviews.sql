-- 設計: DAT-reviews
CREATE TABLE IF NOT EXISTS reviews (
  game_id TEXT PRIMARY KEY,
  game_date DATE NOT NULL,
  published_at TIMESTAMPTZ NOT NULL,
  mark TEXT NOT NULL,
  opening TEXT NOT NULL,
  body TEXT NOT NULL
)
