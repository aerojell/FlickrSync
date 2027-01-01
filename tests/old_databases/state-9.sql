PRAGMA auto_vacuum = 2;
PRAGMA application_id = 1179407193;
PRAGMA user_version = 9;
BEGIN TRANSACTION;
CREATE TABLE activity_hours (            -- kept 90 days
  hour      INTEGER PRIMARY KEY,         -- hours since 1970, UTC
  running_s INTEGER NOT NULL DEFAULT 0, idle_s INTEGER NOT NULL DEFAULT 0, paused_s INTEGER NOT NULL DEFAULT 0,
  allowance_s INTEGER NOT NULL DEFAULT 0, shared_s INTEGER NOT NULL DEFAULT 0, off_s INTEGER NOT NULL DEFAULT 0
);
INSERT INTO "activity_hours" VALUES(1,11,21,31,41,51,61);
INSERT INTO "activity_hours" VALUES(2,12,22,32,42,52,62);
CREATE TABLE api_apps (
  app         TEXT PRIMARY KEY,
  name        TEXT NOT NULL,
  version     TEXT NOT NULL,
  token_hash  BLOB NOT NULL UNIQUE,
  perms       INTEGER NOT NULL,
  paired_t    INTEGER NOT NULL,
  last_used_t INTEGER
) WITHOUT ROWID;
INSERT INTO "api_apps" VALUES('app1','name1','version1',X'1F1F1F1F1F1F1F1F1F1F1F1F1F1F1F1F1F1F1F1F',41,51,61);
INSERT INTO "api_apps" VALUES('app2','name2','version2',X'2020202020202020202020202020202020202020',42,52,62);
CREATE TABLE api_request_files (
  request_id INTEGER NOT NULL,
  i          INTEGER NOT NULL,             -- the file's place in the app's call
  file_id    INTEGER,                      -- NULL once the file has left the index
  cancelled  INTEGER NOT NULL DEFAULT 0,   -- the file was taken off the list by a cancel
  PRIMARY KEY (request_id, i)
) WITHOUT ROWID;
INSERT INTO "api_request_files" VALUES(1,11,1,31);
INSERT INTO "api_request_files" VALUES(2,12,2,32);
CREATE TABLE api_requests (
  id    INTEGER PRIMARY KEY,
  app   TEXT NOT NULL,                     -- the paired app's name
  t     INTEGER NOT NULL,
  note  TEXT,                              -- the app's own words, at most 200 characters
  n     INTEGER NOT NULL,                  -- files accepted
  place TEXT                               -- the folder the new files share, for the Folders tab
);
INSERT INTO "api_requests" VALUES(1,'app1',21,'note1',41,'place1');
INSERT INTO "api_requests" VALUES(2,'app2',22,'note2',42,'place2');
CREATE TABLE decisions (
  sha1      BLOB PRIMARY KEY,
  e         INTEGER NOT NULL,              -- DECISION
  flickr_id INTEGER,                       -- for "same" and "upload again" (the deleted item)
  t         INTEGER NOT NULL,
  computer  TEXT NOT NULL                  -- who decided
) WITHOUT ROWID;
INSERT INTO "decisions" VALUES(X'0101010101010101010101010101010101010101',11,1,31,'computer1');
INSERT INTO "decisions" VALUES(X'0202020202020202020202020202020202020202',12,2,32,'computer2');
CREATE TABLE dirs (
  id        INTEGER PRIMARY KEY,
  folder_id INTEGER NOT NULL,
  path      TEXT NOT NULL,               -- inside the folder, '/' separators; '' for the folder itself
  mtime     INTEGER,                     -- at the last scan, for quick rescans
  UNIQUE (folder_id, path)
);
INSERT INTO "dirs" VALUES(1,1,'path1',31);
INSERT INTO "dirs" VALUES(2,2,'path2',32);
CREATE TABLE events (
  id      INTEGER PRIMARY KEY,
  t       INTEGER NOT NULL,
  level   INTEGER NOT NULL,              -- LEVEL
  code    INTEGER NOT NULL,              -- what happened; wording built when shown
  file_id INTEGER,
  detail  TEXT                           -- short, e.g. Flickr's error message
);
INSERT INTO "events" VALUES(1,11,21,31,1,'detail1');
INSERT INTO "events" VALUES(2,12,22,32,2,'detail2');
CREATE TABLE files (
  id        INTEGER PRIMARY KEY,
  dir_id    INTEGER NOT NULL,
  name      TEXT NOT NULL,
  size      INTEGER NOT NULL,
  mtime     INTEGER NOT NULL,
  kind      INTEGER,                     -- KIND
  fmt       INTEGER,                     -- FORMAT, from the content
  taken     INTEGER,                     -- wall-clock seconds
  width     INTEGER,
  height    INTEGER,
  sha1      BLOB,                        -- only when it had to be hashed
  status    INTEGER NOT NULL,            -- STATUS
  status_t  INTEGER NOT NULL,            -- when status last changed
  reason    INTEGER,                     -- REASON, for skipped files
  how       INTEGER,                     -- HOW, for matched files
  flickr_id INTEGER,
  peer      TEXT,                        -- computer ID, for "uploaded / claimed by another computer"
  dup_id    INTEGER,                     -- the local copy, for "duplicate of a local file"
  UNIQUE (dir_id, name)
);
INSERT INTO "files" VALUES(1,1,'name1',31,41,51,61,71,81,91,X'6565656565656565656565656565656565656565',6,121,131,141,1,'peer1',1);
INSERT INTO "files" VALUES(2,2,'name2',32,42,52,62,72,82,92,X'6666666666666666666666666666666666666666',1,122,132,142,2,'peer2',2);
CREATE TABLE folders (
  id          INTEGER PRIMARY KEY,
  path        TEXT NOT NULL UNIQUE,      -- as shown on this computer
  vol         TEXT,                      -- volume ID of its drive
  mode        INTEGER NOT NULL,          -- MODE
  added_t     INTEGER NOT NULL,
  scan_t      INTEGER,                   -- last finished scan
  completed_t INTEGER,                   -- upload once: first completed
  rescan_t    INTEGER,                   -- upload once: last "Rescan for new files"
  rescan_new  INTEGER,                   -- ... and how many new files it found
  tags        TEXT,                      -- upload once: JSON list of tags for its new uploads (NULL: none)
  tags_t      INTEGER,                   -- when they were last changed, on any computer
  tags_news   TEXT                       -- JSON: the tags last seen, who changed them, when (a change made elsewhere)
);
INSERT INTO "folders" VALUES(1,'path1','vol1',31,41,51,61,71,81,'tags1',101,'tags_news1');
INSERT INTO "folders" VALUES(2,'path2','vol2',32,42,52,62,72,82,'tags2',102,'tags_news2');
CREATE TABLE head_sizes (
  id   INTEGER PRIMARY KEY,               -- Flickr item ID
  size INTEGER NOT NULL,                  -- original size in bytes (an original never changes)
  t    INTEGER NOT NULL                   -- when it was looked up, for dropping the oldest
);
INSERT INTO "head_sizes" VALUES(1,11,21);
INSERT INTO "head_sizes" VALUES(2,12,22);
CREATE TABLE match_notes (
  file_id INTEGER PRIMARY KEY,            -- the files row, which the note goes with
  t       INTEGER NOT NULL,               -- when it was written, for dropping the oldest
  rule    INTEGER NOT NULL,               -- a HOW code, or 0 for none
  cand    INTEGER,                        -- the nearest Flickr item
  width   INTEGER,                        -- the item's dimensions, date taken and size as the catalog knew them
  height  INTEGER,
  taken   INTEGER,
  size    INTEGER,
  ssrc    INTEGER NOT NULL,               -- SIZE_SOURCE
  ruled   INTEGER NOT NULL,               -- candidates the size ruled out
  ncands  INTEGER NOT NULL                -- candidates looked at
);
INSERT INTO "match_notes" VALUES(1,11,21,31,41,51,61,71,81,91,101);
INSERT INTO "match_notes" VALUES(2,12,22,32,42,52,62,72,82,92,102);
CREATE TABLE own_claims (        -- this computer's claims that are still open
  sha1  BLOB PRIMARY KEY,
  since INTEGER NOT NULL,
  t     INTEGER NOT NULL         -- when the claim was last written
) WITHOUT ROWID;
INSERT INTO "own_claims" VALUES(X'0101010101010101010101010101010101010101',11,21);
INSERT INTO "own_claims" VALUES(X'0202020202020202020202020202020202020202',12,22);
CREATE TABLE peer_claims (       -- other computers' newest claim or release of a file, from their claim files
  key      BLOB NOT NULL,        -- the file's SHA-1 (20 bytes), or a token such as catalog-reread as text
  computer TEXT NOT NULL,
  since    INTEGER NOT NULL,     -- when it first claimed it: the earliest wins
  t        INTEGER NOT NULL,     -- when it last renewed or released it
  released INTEGER NOT NULL,     -- 1: it won't send the file
  PRIMARY KEY (key, computer)
) WITHOUT ROWID;
INSERT INTO "peer_claims" VALUES(X'0101010101010101010101010101010101010101','computer1',21,31,41);
INSERT INTO "peer_claims" VALUES(X'0202020202020202020202020202020202020202','computer2',22,32,42);
CREATE TABLE peer_ledger (
  sha1      BLOB PRIMARY KEY,
  e         INTEGER NOT NULL,              -- PEER: 0 upload started, 1 upload finished, 2 confirmed match
  flickr_id INTEGER,                       -- for finished uploads and matches
  computer  TEXT NOT NULL,                 -- who wrote the line
  t         INTEGER NOT NULL
) WITHOUT ROWID;
INSERT INTO "peer_ledger" VALUES(X'0101010101010101010101010101010101010101',11,1,'computer1',41);
INSERT INTO "peer_ledger" VALUES(X'0202020202020202020202020202020202020202',12,2,'computer2',42);
CREATE TABLE review (
  file_id INTEGER PRIMARY KEY,
  t       INTEGER NOT NULL,
  why     INTEGER NOT NULL,              -- WHY
  cands   BLOB NOT NULL                  -- candidate Flickr IDs, 8 bytes each (pack_ids)
);
INSERT INTO "review" VALUES(1,11,21,X'1F1F1F1F1F1F1F1F1F1F1F1F1F1F1F1F1F1F1F1F');
INSERT INTO "review" VALUES(2,12,22,X'2020202020202020202020202020202020202020');
CREATE TABLE skip_archive (                 -- skip entries of files no longer on disk
  id        INTEGER PRIMARY KEY,
  folder_id INTEGER NOT NULL,
  path      TEXT NOT NULL,
  size      INTEGER,
  reason    INTEGER NOT NULL,
  how       INTEGER,
  flickr_id INTEGER,
  peer      TEXT,
  t         INTEGER NOT NULL
);
INSERT INTO "skip_archive" VALUES(1,1,'path1',31,41,51,1,'peer1',81);
INSERT INTO "skip_archive" VALUES(2,2,'path2',32,42,52,2,'peer2',82);
CREATE TABLE state (key TEXT PRIMARY KEY, value) WITHOUT ROWID;
INSERT INTO "state" VALUES('key1','value1');
INSERT INTO "state" VALUES('key2','value2');
INSERT INTO "state" VALUES('peer_claim_positions','{}');
CREATE TABLE totals (                    -- running totals, kept by the triggers below
  folder_id INTEGER NOT NULL,
  status    INTEGER NOT NULL,
  reason    INTEGER NOT NULL,              -- 0 when the file has no skip reason
  n         INTEGER NOT NULL,
  bytes     INTEGER NOT NULL,
  PRIMARY KEY (folder_id, status, reason)
) WITHOUT ROWID;
INSERT INTO "totals" VALUES(1,6,131,1,31);
INSERT INTO "totals" VALUES(2,1,132,1,32);
CREATE TABLE upload_days (               -- rolled-up statistics, kept a year
  day      INTEGER NOT NULL,             -- days since 1970-01-01, local time
  kind     INTEGER NOT NULL,
  files    INTEGER NOT NULL, bytes INTEGER NOT NULL,
  uploaded INTEGER NOT NULL, matched INTEGER NOT NULL, skipped INTEGER NOT NULL, errors INTEGER NOT NULL,
  upload_ms INTEGER NOT NULL,
  PRIMARY KEY (day, kind)
) WITHOUT ROWID;
INSERT INTO "upload_days" VALUES(1,11,21,31,41,51,61,71,81);
INSERT INTO "upload_days" VALUES(2,12,22,32,42,52,62,72,82);
CREATE TABLE upload_stats (              -- raw, one row per processed file, kept 14 days
  t        INTEGER NOT NULL,
  kind     INTEGER NOT NULL,
  size     INTEGER NOT NULL,
  outcome  INTEGER NOT NULL,             -- 0 uploaded, 1 already on Flickr, 2 other skip, 3 error
  hash_ms  INTEGER, check_ms INTEGER, upload_ms INTEGER, wait_ms INTEGER,
  cap_kbs  INTEGER                       -- speed cap in force (0 = none)
);
INSERT INTO "upload_stats" VALUES(1,11,21,31,41,51,61,71,81);
INSERT INTO "upload_stats" VALUES(2,12,22,32,42,52,62,72,82);
CREATE INDEX files_work ON files (status, taken) WHERE status <= 4;
CREATE INDEX files_sha1 ON files (sha1) WHERE sha1 IS NOT NULL;
CREATE INDEX files_uploaded ON files (taken) WHERE status = 6;
CREATE INDEX files_skipped ON files (reason, status_t) WHERE status = 7;
CREATE INDEX skip_archive_reason ON skip_archive (reason, t);
CREATE INDEX peer_ledger_open ON peer_ledger (t) WHERE e < 2;
CREATE INDEX api_request_files_file ON api_request_files (file_id);
CREATE TRIGGER files_requests_delete AFTER DELETE ON files BEGIN
  UPDATE api_request_files SET file_id = NULL WHERE file_id = OLD.id;
END;
CREATE TRIGGER files_match_notes_delete AFTER DELETE ON files BEGIN
  DELETE FROM match_notes WHERE file_id = OLD.id;
END;
CREATE TRIGGER files_totals_insert AFTER INSERT ON files BEGIN
  INSERT INTO totals (folder_id, status, reason, n, bytes) VALUES ((SELECT folder_id FROM dirs WHERE id = NEW.dir_id), NEW.status, coalesce(NEW.reason, 0), +1, +NEW.size) ON CONFLICT (folder_id, status, reason) DO UPDATE SET n = n + 1, bytes = bytes + NEW.size;
END;
CREATE TRIGGER files_totals_delete AFTER DELETE ON files BEGIN
  INSERT INTO totals (folder_id, status, reason, n, bytes) VALUES ((SELECT folder_id FROM dirs WHERE id = OLD.dir_id), OLD.status, coalesce(OLD.reason, 0), -1, -OLD.size) ON CONFLICT (folder_id, status, reason) DO UPDATE SET n = n - 1, bytes = bytes - OLD.size;
END;
CREATE TRIGGER files_totals_update AFTER UPDATE OF status, reason, size, dir_id ON files
WHEN OLD.status IS NOT NEW.status OR OLD.reason IS NOT NEW.reason OR OLD.size IS NOT NEW.size
  OR OLD.dir_id IS NOT NEW.dir_id
BEGIN
  INSERT INTO totals (folder_id, status, reason, n, bytes) VALUES ((SELECT folder_id FROM dirs WHERE id = OLD.dir_id), OLD.status, coalesce(OLD.reason, 0), -1, -OLD.size) ON CONFLICT (folder_id, status, reason) DO UPDATE SET n = n - 1, bytes = bytes - OLD.size;
  INSERT INTO totals (folder_id, status, reason, n, bytes) VALUES ((SELECT folder_id FROM dirs WHERE id = NEW.dir_id), NEW.status, coalesce(NEW.reason, 0), +1, +NEW.size) ON CONFLICT (folder_id, status, reason) DO UPDATE SET n = n + 1, bytes = bytes + NEW.size;
END;
COMMIT;
