-- FlickrSync/drive-index/<vol>/<computer-id>.fsdb.gz (spec 11.7)
-- A gzip-compressed SQLite file; use the newest for a vol. Read-only for other apps.
PRAGMA user_version = 1;

CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);  -- vol, label, written_by, written_t

CREATE TABLE files (
  path   TEXT PRIMARY KEY,      -- from the volume root, '/' separators
  size   INTEGER NOT NULL,
  mtime  INTEGER NOT NULL,      -- UTC seconds
  kind   INTEGER NOT NULL,      -- 0 photo, 1 video, 2 other photo/video FlickrSync doesn't upload (e.g. RAW)
  taken  INTEGER,               -- date taken, local wall-clock seconds (as in 4.4)
  width  INTEGER, height INTEGER,
  sha1   BLOB                   -- 20 bytes, only if FlickrSync hashed it
) WITHOUT ROWID;
