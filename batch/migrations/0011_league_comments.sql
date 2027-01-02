-- 設計: DAT-comments
CREATE TABLE IF NOT EXISTS league_comments (
  league TEXT NOT NULL,
  comment_date DATE NOT NULL,
  body TEXT NOT NULL,
  sources TEXT NOT NULL,
  PRIMARY KEY (league, comment_date)
)
