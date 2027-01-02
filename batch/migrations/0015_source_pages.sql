-- 設計: DAT-pages
CREATE TABLE IF NOT EXISTS source_pages (
  source TEXT NOT NULL,
  path TEXT NOT NULL,
  read_on DATE NOT NULL,
  state TEXT NOT NULL,
  found TEXT NOT NULL,
  PRIMARY KEY (source, path, read_on)
)
