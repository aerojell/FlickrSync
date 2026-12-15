"""The two local databases (PLAN.md -> *Database design and footprint*).

* ``state.db``: what only this computer knows (folders, subfolders, the file
  index, Review, the archived skip log, events, small state values, upload
  statistics, activity, paired apps).
* ``catalog.db``: the Flickr library list, tombstones and aliases. It can
  always be rebuilt, and has the shared snapshot's layout plus the indexes
  matching needs. It's attached to ``state.db`` as ``cat``.

Compact by design: integer IDs, times and codes (labels live in code, below),
20-byte SHA-1 blobs, each subfolder path stored once, partial indexes only
where queries need them.

Both files carry an ``application_id`` and a ``user_version``. Migrations
only move forward; a backup is made first through the ``before_migrate``
hook; a newer database is refused with :class:`NewerDatabase`.

The databases must never be in Google Drive (CLAUDE.md safety rule 9).

Standard library only; Python 3.14+.
"""
from __future__ import annotations

import contextlib
import sqlite3
import threading
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

from cedarwoodcommon import localapi
from flickrcommon import exchange

STATE_FILE = "state.db"
CATALOG_FILE = "catalog.db"
CATALOG = "cat"  #: schema name of the attached catalog
APPLICATION_ID = 0x464C5359  #: "FLSY"
STATE_VERSION = 9  #: 9: match_notes (decision #227); 8: api_requests and api_request_files (decision #180); 7: own_claims, and peer_claims one row per file and computer (#160)
CATALOG_VERSION = 2  #: 2: photos.secret (decision #108)
JOURNAL_LIMIT = 64 << 20


# --------------------------------------------------------------------------- codes (labels only in code)


class Codes:
    """A small set of integer codes with their labels."""

    def __init__(self, **labels: Tuple[int, str]):
        self._by_name = {name: code for name, (code, _) in labels.items()}
        self.labels: Dict[int, str] = {code: label for code, label in labels.values()}
        if len(self.labels) != len(labels):
            raise ValueError("duplicate code")
        for name, code in self._by_name.items():
            setattr(self, name, code)

    def label(self, code: Optional[int]) -> str:
        return self.labels.get(code, "") if code is not None else ""

    def code(self, name: str) -> int:
        return self._by_name[name]

    def __iter__(self):
        return iter(self._by_name.items())


#: A file's place in the pipeline. Codes up to WORKING_MAX are "still to do";
#: the partial index on the queue covers only those.
STATUS = Codes(
    PENDING=(0, "Waiting to be checked"),
    QUEUED=(1, "Waiting to upload"),
    CLAIMED=(2, "Claim settling"),
    UPLOADING=(3, "Uploading"),
    PROBLEM=(4, "Problem"),
    REVIEW=(5, "In Review"),
    UPLOADED=(6, "Uploaded"),
    SKIPPED=(7, "Skipped"),
)
WORKING_MAX = 4

#: Why a file isn't uploaded (PLAN.md -> *Skip log*).
REASON = Codes(
    ON_FLICKR=(1, "Already on Flickr"),
    BY_OTHER=(2, "Uploaded by another computer"),
    CLAIMED_BY_OTHER=(3, "Claimed by another computer"),
    LOCAL_COPY=(4, "Duplicate of a local file"),
    MARKED_SAME=(5, "Marked \"same\" in Review"),
    UNSUPPORTED=(6, "Unsupported format"),
    TOO_LARGE=(7, "Too large"),
    EMPTY=(8, "Empty file"),
    DELETED=(9, "Deleted on Flickr"),
    POSSIBLE_MATCH=(10, "Possible match on Flickr"),
    TYPE_OFF=(11, "Photos or videos turned off in Settings"),
    INTERRUPTED=(12, "Upload interrupted; the user decides"),  # on a Problem only: Retry never touches it
)

#: How a file was matched; the names are the ledger's ``how`` values.
HOW = Codes(exact=(1, "exact"), strong=(2, "strong"), size=(3, "file size"), heic=(4, "HEIC"),
            video=(5, "video"), review=(6, "decided in Review"))
KIND = Codes(photo=(0, "Photo"), video=(1, "Video"))  #: same as the snapshot's ``media``
#: Formats found from file content (cedarwoodcommon.metadata.sniff).
FORMAT = Codes(jpg=(1, "JPEG"), png=(2, "PNG"), gif=(3, "GIF"), tiff=(4, "TIFF"), heic=(5, "HEIC"),
               mp4=(6, "MP4"), mov=(7, "MOV"))
LEVEL = Codes(INFO=(0, "Info"), WARNING=(1, "Warning"), ERROR=(2, "Error"))
MODE = Codes(WATCHED=(0, "Watched"), ONCE=(1, "Upload once"),
             REQUESTED=(2, "Requested by other apps"))  #: one hidden row per drive, never scanned (decision #180)
#: Why a file went to Review.
WHY = Codes(SEVERAL=(1, "Several candidates"), UNCONFIRMED=(2, "Similar, not confirmed"),
            TOMBSTONE=(3, "Possibly deleted on Flickr"))


# --------------------------------------------------------------------------- schemas

def _totals_change(sign: str, row: str) -> str:
    """One trigger statement adding (sign '+') or removing ('-') a file row."""
    return (
        "INSERT INTO totals (folder_id, status, reason, n, bytes) VALUES "
        f"((SELECT folder_id FROM dirs WHERE id = {row}.dir_id), {row}.status, coalesce({row}.reason, 0), "
        f"{sign}1, {sign}{row}.size) "
        f"ON CONFLICT (folder_id, status, reason) DO UPDATE SET n = n {sign} 1, bytes = bytes {sign} {row}.size;"
    )


#: Every change to a file's status, reason, size or subfolder updates the
#: totals in the same transaction, whatever code made it (decision #54).
TOTALS_TRIGGERS = f"""
CREATE TRIGGER files_totals_insert AFTER INSERT ON files BEGIN
  {_totals_change("+", "NEW")}
END;
CREATE TRIGGER files_totals_delete AFTER DELETE ON files BEGIN
  {_totals_change("-", "OLD")}
END;
CREATE TRIGGER files_totals_update AFTER UPDATE OF status, reason, size, dir_id ON files
WHEN OLD.status IS NOT NEW.status OR OLD.reason IS NOT NEW.reason OR OLD.size IS NOT NEW.size
  OR OLD.dir_id IS NOT NEW.dir_id
BEGIN
  {_totals_change("-", "OLD")}
  {_totals_change("+", "NEW")}
END;
"""

#: Other computers' upload history, one row per fingerprint (PLAN.md -> *Storage*). Added in format 2.
PEER_LEDGER_SCHEMA = """
CREATE TABLE peer_ledger (
  sha1      BLOB PRIMARY KEY,
  e         INTEGER NOT NULL,              -- PEER: 0 upload started, 1 upload finished, 2 confirmed match
  flickr_id INTEGER,                       -- for finished uploads and matches
  computer  TEXT NOT NULL,                 -- who wrote the line
  t         INTEGER NOT NULL
) WITHOUT ROWID;
CREATE INDEX peer_ledger_open ON peer_ledger (t) WHERE e < 2;
"""
#: ``peer_ledger.e``
PEER = Codes(STARTED=(0, "Upload started"), DONE=(1, "Upload finished"), MATCH=(2, "Confirmed match"))

#: Upload requests from paired apps (spec 12.5; decision #180). A file requested through the API is an ordinary ``files``
#: row in a ``MODE.REQUESTED`` folder (one per drive, rooted at the drive); these tables say which request it came from.
REQUESTS_SCHEMA = """
CREATE TABLE api_requests (
  id    INTEGER PRIMARY KEY,
  app   TEXT NOT NULL,                     -- the paired app's name
  t     INTEGER NOT NULL,
  note  TEXT,                              -- the app's own words, at most 200 characters
  n     INTEGER NOT NULL,                  -- files accepted
  place TEXT                               -- the folder the new files share, for the Folders tab
);
CREATE TABLE api_request_files (
  request_id INTEGER NOT NULL,
  i          INTEGER NOT NULL,             -- the file's place in the app's call
  file_id    INTEGER,                      -- NULL once the file has left the index
  cancelled  INTEGER NOT NULL DEFAULT 0,   -- the file was taken off the list by a cancel
  PRIMARY KEY (request_id, i)
) WITHOUT ROWID;
CREATE INDEX api_request_files_file ON api_request_files (file_id);
"""
#: A file row that leaves the index, by any route, is let go by the request that listed it: its number can be given to
#: a new file, which the request must not then report as its own.
REQUESTS_TRIGGER = """
CREATE TRIGGER files_requests_delete AFTER DELETE ON files BEGIN
  UPDATE api_request_files SET file_id = NULL WHERE file_id = OLD.id;
END;
"""

#: The evidence behind a risky matching decision (decision #227), local only. Added in format 9.
MATCH_NOTES_MAX = 50_000  #: rows kept; the oldest go first
#: ``match_notes.ssrc``: where the nearest candidate's size came from.
SIZE_SOURCE = Codes(NONE=(0, "none asked"), REMEMBERED=(1, "remembered"), LOOKED_UP=(2, "looked up"),
                    NO_SIZE=(3, "Flickr gave none"), UNKNOWN=(4, "unknown"))
MATCH_NOTES_SCHEMA = """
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
"""
MATCH_NOTES_TRIGGER = """
CREATE TRIGGER files_match_notes_delete AFTER DELETE ON files BEGIN
  DELETE FROM match_notes WHERE file_id = OLD.id;
END;
"""

#: The user's Review decisions from every computer, one row per file fingerprint. Added in format 3.
DECISIONS_SCHEMA = """
CREATE TABLE decisions (
  sha1      BLOB PRIMARY KEY,
  e         INTEGER NOT NULL,              -- DECISION
  flickr_id INTEGER,                       -- for "same" and "upload again" (the deleted item)
  t         INTEGER NOT NULL,
  computer  TEXT NOT NULL                  -- who decided
) WITHOUT ROWID;
"""
#: Sizes of Flickr originals found with HEAD requests, by Flickr ID. Added in format 5 (decision #77).
PEER_CLAIMS_SCHEMA = """
CREATE TABLE peer_claims (       -- other computers' newest claim or release of a file, from their claim files
  key      BLOB NOT NULL,        -- the file's SHA-1 (20 bytes), or a token such as catalog-reread as text
  computer TEXT NOT NULL,
  since    INTEGER NOT NULL,     -- when it first claimed it: the earliest wins
  t        INTEGER NOT NULL,     -- when it last renewed or released it
  released INTEGER NOT NULL,     -- 1: it won't send the file
  PRIMARY KEY (key, computer)
) WITHOUT ROWID;
CREATE TABLE own_claims (        -- this computer's claims that are still open
  sha1  BLOB PRIMARY KEY,
  since INTEGER NOT NULL,
  t     INTEGER NOT NULL         -- when the claim was last written
) WITHOUT ROWID;
"""
HEAD_SIZES_MAX = 20_000  #: rows kept; the oldest go first
HEAD_SIZES_SCHEMA = """
CREATE TABLE head_sizes (
  id   INTEGER PRIMARY KEY,               -- Flickr item ID
  size INTEGER NOT NULL,                  -- original size in bytes (an original never changes)
  t    INTEGER NOT NULL                   -- when it was looked up, for dropping the oldest
);
"""
#: ``decisions.e``
DECISION = Codes(SAME=(1, "Same, skip"), UPLOAD=(2, "Upload anyway"), UPLOAD_AGAIN=(3, "Upload again"))
#: ``events.code``; the wording is built when shown.
EVENT = Codes(REMOVED_BY_APP=(1, "Removed from disk by another app"), MOVED_BY_APP=(2, "Moved by another app"),
              UPLOAD_PROBLEM=(3, "A file could not be uploaded"),
              JOB_PROBLEM=(4, "A background job failed"))

STATE_SCHEMA = f"""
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
CREATE TABLE dirs (
  id        INTEGER PRIMARY KEY,
  folder_id INTEGER NOT NULL,
  path      TEXT NOT NULL,               -- inside the folder, '/' separators; '' for the folder itself
  mtime     INTEGER,                     -- at the last scan, for quick rescans
  UNIQUE (folder_id, path)
);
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
CREATE INDEX files_work ON files (status, taken) WHERE status <= {WORKING_MAX};
CREATE INDEX files_sha1 ON files (sha1) WHERE sha1 IS NOT NULL;
CREATE INDEX files_uploaded ON files (taken) WHERE status = {STATUS.UPLOADED};
CREATE INDEX files_skipped ON files (reason, status_t) WHERE status = {STATUS.SKIPPED};
CREATE TABLE review (
  file_id INTEGER PRIMARY KEY,
  t       INTEGER NOT NULL,
  why     INTEGER NOT NULL,              -- WHY
  cands   BLOB NOT NULL                  -- candidate Flickr IDs, 8 bytes each (pack_ids)
);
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
CREATE INDEX skip_archive_reason ON skip_archive (reason, t);
CREATE TABLE events (
  id      INTEGER PRIMARY KEY,
  t       INTEGER NOT NULL,
  level   INTEGER NOT NULL,              -- LEVEL
  code    INTEGER NOT NULL,              -- what happened; wording built when shown
  file_id INTEGER,
  detail  TEXT                           -- short, e.g. Flickr's error message
);
CREATE TABLE state (key TEXT PRIMARY KEY, value) WITHOUT ROWID;
CREATE TABLE upload_stats (              -- raw, one row per processed file, kept 14 days
  t        INTEGER NOT NULL,
  kind     INTEGER NOT NULL,
  size     INTEGER NOT NULL,
  outcome  INTEGER NOT NULL,             -- 0 uploaded, 1 already on Flickr, 2 other skip, 3 error
  hash_ms  INTEGER, check_ms INTEGER, upload_ms INTEGER, wait_ms INTEGER,
  cap_kbs  INTEGER                       -- speed cap in force (0 = none)
);
CREATE TABLE upload_days (               -- rolled-up statistics, kept a year
  day      INTEGER NOT NULL,             -- days since 1970-01-01, local time
  kind     INTEGER NOT NULL,
  files    INTEGER NOT NULL, bytes INTEGER NOT NULL,
  uploaded INTEGER NOT NULL, matched INTEGER NOT NULL, skipped INTEGER NOT NULL, errors INTEGER NOT NULL,
  upload_ms INTEGER NOT NULL,
  PRIMARY KEY (day, kind)
) WITHOUT ROWID;
CREATE TABLE activity_hours (            -- kept 90 days
  hour      INTEGER PRIMARY KEY,         -- hours since 1970, UTC
  running_s INTEGER NOT NULL DEFAULT 0, idle_s INTEGER NOT NULL DEFAULT 0, paused_s INTEGER NOT NULL DEFAULT 0,
  allowance_s INTEGER NOT NULL DEFAULT 0, shared_s INTEGER NOT NULL DEFAULT 0, off_s INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE totals (                    -- running totals, kept by the triggers below
  folder_id INTEGER NOT NULL,
  status    INTEGER NOT NULL,
  reason    INTEGER NOT NULL,              -- 0 when the file has no skip reason
  n         INTEGER NOT NULL,
  bytes     INTEGER NOT NULL,
  PRIMARY KEY (folder_id, status, reason)
) WITHOUT ROWID;
""" + PEER_LEDGER_SCHEMA + DECISIONS_SCHEMA + HEAD_SIZES_SCHEMA + PEER_CLAIMS_SCHEMA + REQUESTS_SCHEMA + REQUESTS_TRIGGER + MATCH_NOTES_SCHEMA + MATCH_NOTES_TRIGGER + TOTALS_TRIGGERS + localapi.SCHEMA.replace("IF NOT EXISTS ", "")

#: The snapshot's tables (spec 4.4) plus the indexes matching needs.
CATALOG_SCHEMA = exchange.SNAPSHOT_SCHEMA + """
CREATE INDEX photos_taken ON photos (taken);
CREATE INDEX photos_title ON photos (title COLLATE NOCASE);
CREATE INDEX photos_sha1 ON photos (sha1) WHERE sha1 IS NOT NULL;
CREATE INDEX tombstones_taken ON tombstones (taken);
CREATE INDEX tombstones_title ON tombstones (title COLLATE NOCASE);
CREATE INDEX tombstones_sha1 ON tombstones (sha1) WHERE sha1 IS NOT NULL;
CREATE INDEX aliases_id ON aliases (id);
CREATE INDEX aliases_taken ON aliases (taken);
CREATE INDEX aliases_title ON aliases (title COLLATE NOCASE);
"""

Migration = Callable[[sqlite3.Connection, str], None]
#: Forward-only migrations: {"state" | "catalog": {new_version: function(con, schema_name)}}.


def _state_2(con: sqlite3.Connection, schema: str) -> None:
    """Format 2: other computers' upload history."""
    for statement in PEER_LEDGER_SCHEMA.split(";"):
        if statement.strip():
            con.execute(statement)


def _state_3(con: sqlite3.Connection, schema: str) -> None:
    """Format 3: the user's Review decisions from every computer."""
    for statement in DECISIONS_SCHEMA.split(";"):
        if statement.strip():
            con.execute(statement)


def _state_4(con: sqlite3.Connection, schema: str) -> None:
    """Format 4: an index of uploaded files by date taken, so the HEIC/JPG twin check can see a twin that
    has uploaded but isn't in the library list yet."""
    con.execute(f"CREATE INDEX files_uploaded ON files (taken) WHERE status = {STATUS.UPLOADED}")


def _state_5(con: sqlite3.Connection, schema: str) -> None:
    """Format 5: remembered HEAD sizes and other computers' claims (decision #77)."""
    for statement in HEAD_SIZES_SCHEMA.split(";"):
        if statement.strip():
            con.execute(statement)  # peer_claims is made by format 7, which every older database goes on to


def _catalog_2(con: sqlite3.Connection, schema: str) -> None:
    """Format 2: each photo's ordinary secret, for Review previews (decision #108). It is filled in by the next full
    read of the library, which ``secrets_pending`` asks for."""
    con.execute(f"ALTER TABLE {schema}.photos ADD COLUMN secret TEXT")
    con.execute(f"INSERT OR REPLACE INTO {schema}.meta (key, value) VALUES ('secrets_pending', '1')")


def _state_6(con: sqlite3.Connection, schema: str) -> None:
    """Format 6: tags for upload-once folders, kept in step between computers (decision #112)."""
    for column in ("tags TEXT", "tags_t INTEGER", "tags_news TEXT"):
        con.execute(f"ALTER TABLE folders ADD COLUMN {column}")


def _state_7(con: sqlite3.Connection, schema: str) -> None:
    """Format 7: claims with two times and releases (decision #160). The other computers' claim files are read again."""
    con.execute("DROP TABLE IF EXISTS peer_claims")
    for statement in PEER_CLAIMS_SCHEMA.split(";"):
        if statement.strip():
            con.execute(statement)
    con.execute("DELETE FROM state WHERE key = 'peer_claim_positions'")


def _state_8(con: sqlite3.Connection, schema: str) -> None:
    """Format 8: upload requests from paired apps (decision #180)."""
    for statement in REQUESTS_SCHEMA.split(";"):
        if statement.strip():
            con.execute(statement)
    con.execute(REQUESTS_TRIGGER)


def _state_9(con: sqlite3.Connection, schema: str) -> None:
    """Format 9: the evidence behind risky matching decisions (decision #227)."""
    for statement in MATCH_NOTES_SCHEMA.split(";"):
        if statement.strip():
            con.execute(statement)
    con.execute(MATCH_NOTES_TRIGGER)


MIGRATIONS: Dict[str, Dict[int, Migration]] = {"state": {2: _state_2, 3: _state_3, 4: _state_4, 5: _state_5,
                                                         6: _state_6, 7: _state_7, 8: _state_8, 9: _state_9},
                                               "catalog": {2: _catalog_2}}


# --------------------------------------------------------------------------- errors


class DatabaseError(Exception):
    pass


class NewerDatabase(DatabaseError):
    """The database was migrated by a newer FlickrSync. Offer the backup made
    before that update instead of guessing (PLAN.md -> *Installing and updating*)."""

    def __init__(self, which: str, found: int, known: int):
        super().__init__(f"{which} is from a newer FlickrSync (format {found}; this version knows {known}). "
                         "Update FlickrSync, or restore the backup made before the update.")
        self.which, self.found, self.known = which, found, known


class InGoogleDrive(DatabaseError):
    pass


# --------------------------------------------------------------------------- helpers


def pack_ids(ids: Sequence[int]) -> bytes:
    """Flickr IDs as 8-byte big-endian integers (Review candidates)."""
    return b"".join(int(i).to_bytes(8, "big") for i in ids)


def unpack_ids(blob: bytes) -> Tuple[int, ...]:
    return tuple(int.from_bytes(blob[i:i + 8], "big") for i in range(0, len(blob), 8))


_CLOUD_MARKERS = ("GoogleDrive-", "Google Drive", "My Drive", "Shared drives")


def _check_not_in_drive(folder: Path, drive_location: Optional[str]) -> None:
    """Refuse a data folder inside Google Drive (safety rule 9): inside the
    chosen Drive location, or with a Google Drive folder name on its path."""
    resolved = folder.resolve()
    if drive_location:
        drive = Path(drive_location).resolve()
        if resolved == drive or drive in resolved.parents:
            raise InGoogleDrive("the databases can't be inside the Google Drive folder")
    for part in resolved.parts:
        if any(part == m or part.startswith(m) for m in _CLOUD_MARKERS):
            raise InGoogleDrive(f"the databases can't be in Google Drive ({resolved})")


def _wal(con: sqlite3.Connection, schema: str) -> None:
    """Write-ahead logging (stored in the file, so set once per database)."""
    con.execute(f"PRAGMA {schema}.journal_mode = WAL")


def _connection_pragmas(con: sqlite3.Connection) -> None:
    """Settings that last only as long as one connection."""
    con.execute("PRAGMA busy_timeout = 30000")
    for schema in ("main", CATALOG):
        con.execute(f"PRAGMA {schema}.synchronous = NORMAL")
        con.execute(f"PRAGMA {schema}.journal_size_limit = {JOURNAL_LIMIT}")


def _prepare(con: sqlite3.Connection, schema: str, which: str, version: int, create_sql: str,
             migrations: Mapping[int, Migration], before_migrate: Optional[Callable[[str, int, int], None]]) -> str:
    """Create, check or migrate one database. Returns "created", "ok" or "migrated"."""
    app_id = con.execute(f"PRAGMA {schema}.application_id").fetchone()[0]
    found = con.execute(f"PRAGMA {schema}.user_version").fetchone()[0]
    tables = con.execute(f"SELECT count(*) FROM {schema}.sqlite_master").fetchone()[0]
    if tables == 0 and found == 0:
        con.execute(f"PRAGMA {schema}.auto_vacuum = INCREMENTAL")  # before the first table
        _wal(con, schema)
        sql = create_sql if schema == "main" else _qualify(create_sql, schema)
        con.executescript("BEGIN;" + sql + f"PRAGMA {schema}.application_id = {APPLICATION_ID};"
                          f"PRAGMA {schema}.user_version = {version}; COMMIT;")
        return "created"
    if app_id != APPLICATION_ID:
        raise DatabaseError(f"{which} isn't a FlickrSync database")
    _wal(con, schema)
    if found > version:
        raise NewerDatabase(which, found, version)
    if found == version:
        return "ok"
    missing = [v for v in range(found + 1, version + 1) if v not in migrations]
    if missing:
        raise DatabaseError(f"no migration for {which} to format {missing[0]}")
    if before_migrate is None:
        raise DatabaseError(f"{which} needs migrating, and a backup must be made first")
    before_migrate(which, found, version)
    for v in range(found + 1, version + 1):
        con.execute("BEGIN")
        try:
            migrations[v](con, schema)
            con.execute(f"PRAGMA {schema}.user_version = {v}")
            con.execute("COMMIT")
        except BaseException:
            con.execute("ROLLBACK")
            raise
    return "migrated"


def _qualify(sql: str, schema: str) -> str:
    """Put CREATE TABLE / CREATE INDEX into an attached schema."""
    out = sql.replace("CREATE TABLE ", f"CREATE TABLE {schema}.")
    for kind in ("CREATE INDEX ", "CREATE UNIQUE INDEX "):
        out = out.replace(kind, f"{kind}{schema}.")
    return out


# --------------------------------------------------------------------------- the database


#: The most file changes one transaction reports to the change feed (the feed itself keeps 100,000); a bigger one
#: makes every app's cursor reset instead.
PENDING_MAX = 100_000


class Database:
    """``state.db`` with ``catalog.db`` attached as ``cat``.

    ``connect()`` gives each thread its own connection (SQLite connections
    aren't shared between threads). Connections are in autocommit mode; use
    :meth:`transaction` to group writes.
    """

    def __init__(self, folder: Path, *, drive_location: Optional[str] = None,
                 before_migrate: Optional[Callable[[str, int, int], None]] = None,
                 migrations: Optional[Mapping[str, Mapping[int, Migration]]] = None,
                 state_version: int = STATE_VERSION, catalog_version: int = CATALOG_VERSION):
        self.folder = Path(folder)
        _check_not_in_drive(self.folder, drive_location)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.state_path = self.folder / STATE_FILE
        self.catalog_path = self.folder / CATALOG_FILE
        self._local = threading.local()
        self._all: list = []
        self._lock = threading.Lock()
        #: Called with a file's ID after a change to the file's status, reason or Flickr ID is committed, and when a
        #: file is added (set by the local API's change feed, 9e-2b; nothing is stored).
        self.on_file_change: Optional[Callable[[int], None]] = None
        #: Called instead when a transaction changed more than :data:`PENDING_MAX` files and the IDs were not kept.
        self.on_changes_lost: Optional[Callable[[], None]] = None
        self._watching = False
        migrations = migrations if migrations is not None else MIGRATIONS
        con = self._open()
        try:
            self.opened = {
                "state": _prepare(con, "main", STATE_FILE, state_version, STATE_SCHEMA,
                                  migrations.get("state", {}), before_migrate),
                "catalog": _prepare(con, CATALOG, CATALOG_FILE, catalog_version, CATALOG_SCHEMA,
                                    migrations.get("catalog", {}), before_migrate),
            }
            self._watching = True
            self._watch_files(con)
        except BaseException:
            self.close()  # never leave the files locked (Windows)
            raise

    def _open(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.state_path, isolation_level=None, timeout=30, check_same_thread=False)
        try:
            con.execute(f"ATTACH DATABASE ? AS {CATALOG}", (str(self.catalog_path),))
            _connection_pragmas(con)
            if self._watching:
                self._watch_files(con)
        except BaseException:
            con.close()
            raise
        self._local.con = con
        with self._lock:
            self._all.append(con)
        return con

    def _watch_files(self, con: sqlite3.Connection) -> None:
        """Tell :attr:`on_file_change` about changes made on this connection, from one place instead of the twenty
        that write ``files``. Temporary triggers belong to the connection and are never stored, so no other program,
        backup or older version of FlickrSync can meet them (the trigger would fail without its function)."""
        con.create_function("fs_changed", 1, self._file_changed)
        for name, event in (("added", "INSERT"), ("changed", "UPDATE OF status, reason, flickr_id")):
            con.execute(f"CREATE TEMP TRIGGER fs_{name} AFTER {event} ON main.files BEGIN SELECT fs_changed(NEW.id); END")

    def _file_changed(self, file_id: int) -> int:
        """Runs inside the writing statement. Inside a transaction the ID waits for the commit (a reader woken before
        it would read the old state, and nothing would wake it again); a rollback forgets it."""
        if self.on_file_change is None:
            return 0
        if getattr(self._local, "depth", 0):
            pending = getattr(self._local, "pending", None)
            if pending is None:
                pending = self._local.pending = []
            if len(pending) < PENDING_MAX:
                pending.append(file_id)
            else:  # too many to follow: the commit says so, and the feed tells every app to look its files up again
                self._local.overflow = True
        else:
            self._tell(file_id)
        return 0

    def _tell(self, file_id: int) -> None:
        hook = self.on_file_change
        if hook is not None:
            try:
                hook(file_id)
            except Exception:  # a write never fails because of the feed
                pass

    def connect(self) -> sqlite3.Connection:
        """This thread's connection (made on first use)."""
        con = getattr(self._local, "con", None)
        return con if con is not None else self._open()

    @property
    def con(self) -> sqlite3.Connection:
        return self.connect()

    @contextlib.contextmanager
    def transaction(self, immediate: bool = True) -> Iterator[sqlite3.Connection]:
        """Group writes. A transaction opened inside another one on the same thread joins it (so a caller
        can commit many small changes in one chunk); an error anywhere rolls the whole thing back."""
        con = self.connect()
        depth = getattr(self._local, "depth", 0)
        if depth:
            self._local.depth = depth + 1
            try:
                yield con
            finally:
                self._local.depth -= 1
            return
        con.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
        self._local.depth = 1
        try:
            yield con
        except BaseException:
            self._local.depth = 0
            self._local.pending = None
            self._local.overflow = False
            con.execute("ROLLBACK")
            raise
        self._local.depth = 0
        con.execute("COMMIT")
        pending, self._local.pending = getattr(self._local, "pending", None), None
        overflow, self._local.overflow = getattr(self._local, "overflow", False), False
        if overflow:
            lost = self.on_changes_lost
            if lost is not None:
                try:
                    lost()
                except Exception:
                    pass
        for file_id in pending or ():
            self._tell(file_id)

    def close_thread(self) -> None:
        """Close this thread's connection (a thread that is ending calls this)."""
        con = getattr(self._local, "con", None)
        if con is None:
            return
        self._local.con = None
        with self._lock:
            if con in self._all:
                self._all.remove(con)
        with contextlib.suppress(sqlite3.Error):
            con.close()

    def close(self) -> None:
        with self._lock:
            cons, self._all = self._all, []
        for c in cons:
            with contextlib.suppress(sqlite3.Error):
                c.close()
        self._local = threading.local()

    def __enter__(self) -> "Database":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ----------------------------------------------------------------- small state values

    def get_state(self, key: str, default=None):
        row = self.con.execute("SELECT value FROM state WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default

    def set_state(self, key: str, value) -> None:
        self.con.execute("INSERT INTO state (key, value) VALUES (?, ?) "
                         "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))

    # ----------------------------------------------------------------- sizes

    def table_sizes(self) -> Dict[str, int]:
        """Bytes per table and index (``dbstat`` where available, else page counts)."""
        con = self.con
        out: Dict[str, int] = {}
        for schema in ("main", CATALOG):
            try:
                for name, size in con.execute(f"SELECT name, sum(pgsize) FROM dbstat('{schema}') GROUP BY name"):
                    out[f"{schema}.{name}"] = size
            except sqlite3.OperationalError:
                page = con.execute(f"PRAGMA {schema}.page_size").fetchone()[0]
                count = con.execute(f"PRAGMA {schema}.page_count").fetchone()[0]
                out[f"{schema}.(all)"] = page * count
        return out


# --------------------------------------------------------------------------- running totals

_RECOUNT = ("SELECT d.folder_id, f.status, coalesce(f.reason, 0), count(*), sum(f.size) "
            "FROM files f JOIN dirs d ON d.id = f.dir_id GROUP BY 1, 2, 3")


def rebuild_totals(database: "Database") -> bool:
    """Recount the totals from the file index (nightly). Returns True if the
    kept totals were already right. Rows that reached zero are dropped."""
    with database.transaction() as con:
        fresh = {r[:3]: r[3:] for r in con.execute(_RECOUNT)}
        kept = {r[:3]: r[3:] for r in con.execute(
            "SELECT folder_id, status, reason, n, bytes FROM totals WHERE n != 0 OR bytes != 0")}
        con.execute("DELETE FROM totals")
        con.executemany("INSERT INTO totals VALUES (?,?,?,?,?)", (k + v for k, v in fresh.items()))
    return fresh == kept


def folder_totals(database: "Database", folder_id: Optional[int] = None) -> Dict[Tuple[int, int], Tuple[int, int]]:
    """``{(status, reason): (files, bytes)}`` for one folder, or for all folders."""
    sql = "SELECT status, reason, sum(n), sum(bytes) FROM totals"
    args: tuple = ()
    if folder_id is not None:
        sql += " WHERE folder_id = ?"
        args = (folder_id,)
    return {(s, r): (n, b) for s, r, n, b in database.con.execute(sql + " GROUP BY 1, 2", args) if n}


# --------------------------------------------------------------------------- housekeeping (when idle)

RAW_STATS_DAYS = 14
DAILY_STATS_DAYS = 365
ACTIVITY_DAYS = 90
MAX_EVENTS = 2000
COMPACT_FREE_FRACTION = 0.20
_SCHEMAS = ("main", CATALOG)


def free_fraction(database: "Database", schema: str = "main") -> float:
    con = database.con
    pages = con.execute(f"PRAGMA {schema}.page_count").fetchone()[0]
    free = con.execute(f"PRAGMA {schema}.freelist_count").fetchone()[0]
    return free / pages if pages else 0.0


def return_free_pages(database: "Database", pages: int = 0) -> None:
    """``incremental_vacuum``: give free pages back to the disk (0 = all)."""
    con = database.con
    for schema in _SCHEMAS:
        con.execute(f"PRAGMA {schema}.incremental_vacuum({int(pages)})").fetchall()


def checkpoint(database: "Database") -> None:
    """Fold the write-ahead logs into the databases and shrink them to nothing."""
    for schema in _SCHEMAS:
        database.con.execute(f"PRAGMA {schema}.wal_checkpoint(TRUNCATE)").fetchall()


def compact_if_needed(database: "Database", *, idle: bool, on_power: bool) -> List[str]:
    """``VACUUM`` a database whose free space is over 20%, only when idle and
    on power. Returns the schemas compacted."""
    done: List[str] = []
    if not (idle and on_power):
        return done
    for schema in _SCHEMAS:
        if free_fraction(database, schema) > COMPACT_FREE_FRACTION:
            database.con.execute(f"VACUUM {schema}")
            done.append(schema)
    return done


def roll_up_stats(database: "Database", now: int, utc_offset: int = 0) -> int:
    """Roll raw ``upload_stats`` older than 14 days into one row per local day
    and kind, and drop daily rows older than a year. Returns raw rows rolled up."""
    cutoff = now - RAW_STATS_DAYS * 86400
    day = f"(t + {int(utc_offset)}) / 86400"
    with database.transaction() as con:
        con.execute(
            f"INSERT INTO upload_days (day, kind, files, bytes, uploaded, matched, skipped, errors, upload_ms) "
            f"SELECT {day}, kind, count(*), sum(size), sum(outcome = 0), sum(outcome = 1), sum(outcome = 2), "
            f"sum(outcome = 3), coalesce(sum(upload_ms), 0) FROM upload_stats WHERE t < ? GROUP BY 1, 2 "
            f"ON CONFLICT (day, kind) DO UPDATE SET files = files + excluded.files, bytes = bytes + excluded.bytes, "
            f"uploaded = uploaded + excluded.uploaded, matched = matched + excluded.matched, "
            f"skipped = skipped + excluded.skipped, errors = errors + excluded.errors, "
            f"upload_ms = upload_ms + excluded.upload_ms", (cutoff,))
        rolled = con.execute("DELETE FROM upload_stats WHERE t < ?", (cutoff,)).rowcount
        con.execute("DELETE FROM upload_days WHERE day < ?", ((now + utc_offset) // 86400 - DAILY_STATS_DAYS,))
    return rolled


def prune(database: "Database", now: int) -> Dict[str, int]:
    """Drop activity hours older than 90 days and events beyond the newest 2,000."""
    with database.transaction() as con:
        hours = con.execute("DELETE FROM activity_hours WHERE hour < ?",
                            (now // 3600 - ACTIVITY_DAYS * 24,)).rowcount
        events = con.execute(
            "DELETE FROM events WHERE id <= (SELECT id FROM events ORDER BY id DESC LIMIT 1 OFFSET ?)",
            (MAX_EVENTS,)).rowcount
    return {"activity_hours": hours, "events": events}


def idle_housekeeping(database: "Database", *, on_power: bool) -> Dict[str, object]:
    """The light work done whenever FlickrSync is idle."""
    return_free_pages(database)
    checkpoint(database)
    return {"compacted": compact_if_needed(database, idle=True, on_power=on_power)}


def nightly_housekeeping(database: "Database", now: int, utc_offset: int = 0) -> Dict[str, object]:
    """Once a day: exact totals, statistics roll-up, pruning, query statistics."""
    report: Dict[str, object] = {"totals_were_right": rebuild_totals(database),
                                 "stats_rolled_up": roll_up_stats(database, now, utc_offset)}
    report.update(prune(database, now))
    database.con.execute("PRAGMA optimize")
    return report
