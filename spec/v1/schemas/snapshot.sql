-- FlickrSync/shared/snapshots/<computer-id>-latest.fsdb.gz (spec 4.4)
-- A gzip-compressed SQLite 3 database. Copy it out of Google Drive, decompress, open read-only.
PRAGMA user_version = 1;

CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
-- keys: account_nsid, written_by (computer ID), written_t, watermark_t (newest upload time included),
--       full_read_t (time of the last full re-read), format_minor

CREATE TABLE photos (
  id        INTEGER PRIMARY KEY,   -- Flickr item ID
  media     INTEGER NOT NULL,      -- 0 photo, 1 video
  taken     INTEGER,               -- date taken, local wall-clock seconds since 1970-01-01 00:00:00 (no time zone)
  taken_gran INTEGER,              -- Flickr's datetakengranularity: 0 exact, 4 month, 6 year, 8 circa
  uploaded  INTEGER NOT NULL,      -- upload time, UTC seconds
  width     INTEGER,               -- original width
  height    INTEGER,               -- original height
  format    TEXT,                  -- originalformat, e.g. 'jpg'
  title     TEXT,
  server    TEXT,                  -- for building the original's URL
  osecret   TEXT,                  -- original secret, for building the original's URL
  sha1      BLOB,                  -- 20 bytes, from the flickrsync:sha1= tag; NULL if none
  by        TEXT,                  -- from the flickrsync:by= tag; NULL if none
  secret    TEXT                   -- the photo's ordinary secret, for building preview URLs (v1.7); NULL until read
);

CREATE TABLE tombstones (
  id        INTEGER PRIMARY KEY,   -- the deleted Flickr item ID
  deleted_t INTEGER NOT NULL,      -- when it was deleted, or when it was found missing
  source    TEXT NOT NULL,         -- 'app:<app-name>' or 'reread'
  media INTEGER, taken INTEGER, width INTEGER, height INTEGER, format TEXT, title TEXT,
  size      INTEGER,               -- original size in bytes, if known
  sha1      BLOB                   -- 20 bytes, if the item had a flickrsync tag
);

CREATE TABLE aliases (            -- earlier values of edited items, so old local files still match
  id     INTEGER NOT NULL,        -- Flickr item ID (in photos)
  taken  INTEGER,                 -- an earlier date taken, same encoding as photos.taken
  title  TEXT,                    -- an earlier title
  seen_t INTEGER NOT NULL
);
