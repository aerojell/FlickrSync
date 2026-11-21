-- CedarwoodApps-local/<app-name>/fingerprints.db (spec 11.5)
-- Kept up to date by the app (WAL mode); FlickrSync opens it read-only and trusts a row
-- only when size and mtime match the file exactly.
PRAGMA user_version = 1;

CREATE TABLE files (
  vol   TEXT NOT NULL,
  path  TEXT NOT NULL,          -- from the volume root, '/' separators
  size  INTEGER NOT NULL,
  mtime INTEGER NOT NULL,       -- UTC seconds
  sha1  BLOB NOT NULL,          -- 20 bytes, SHA-1 of the whole file
  t     INTEGER NOT NULL,       -- when it was hashed
  PRIMARY KEY (vol, path)
) WITHOUT ROWID;
