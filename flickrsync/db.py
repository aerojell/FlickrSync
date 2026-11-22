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

Standard library only; Python 3.10+.
"""
from __future__ import annotations

import contextlib
import sqlite3
import threading
from pathlib import Path
from typing import Callable, Dict, Iterator, Mapping, Optional, Sequence, Tuple

from cedarwoodcommon import localapi
from flickrcommon import exchange

STATE_FILE = "state.db"
CATALOG_FILE = "catalog.db"
CATALOG = "cat"  #: schema name of the attached catalog
APPLICATION_ID = 0x464C5359  #: "FLSY"
STATE_VERSION = 1
CATALOG_VERSION = 1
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
)

#: How a file was matched; the names are the ledger's ``how`` values.
HOW = Codes(exact=(1, "exact"), strong=(2, "strong"), size=(3, "file size"), heic=(4, "HEIC"),
            video=(5, "video"), review=(6, "decided in Review"))
KIND = Codes(photo=(0, "Photo"), video=(1, "Video"))  #: same as the snapshot's ``media``
#: Formats found from file content (cedarwoodcommon.metadata.sniff).
FORMAT = Codes(jpg=(1, "JPEG"), png=(2, "PNG"), gif=(3, "GIF"), tiff=(4, "TIFF"), heic=(5, "HEIC"),
               mp4=(6, "MP4"), mov=(7, "MOV"))
LEVEL = Codes(INFO=(0, "Info"), WARNING=(1, "Warning"), ERROR=(2, "Error"))
MODE = Codes(WATCHED=(0, "Watched"), ONCE=(1, "Upload once"))
#: Why a file went to Review.
WHY = Codes(SEVERAL=(1, "Several candidates"), UNCONFIRMED=(2, "Similar, not confirmed"),
            TOMBSTONE=(3, "Possibly deleted on Flickr"))


# --------------------------------------------------------------------------- schemas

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
  rescan_new  INTEGER                    -- ... and how many new files it found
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
""" + localapi.SCHEMA.replace("IF NOT EXISTS ", "")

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
MIGRATIONS: Dict[str, Dict[int, Migration]] = {"state": {}, "catalog": {}}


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
        migrations = migrations if migrations is not None else MIGRATIONS
        con = self._open()
        try:
            self.opened = {
                "state": _prepare(con, "main", STATE_FILE, state_version, STATE_SCHEMA,
                                  migrations.get("state", {}), before_migrate),
                "catalog": _prepare(con, CATALOG, CATALOG_FILE, catalog_version, CATALOG_SCHEMA,
                                    migrations.get("catalog", {}), before_migrate),
            }
        except BaseException:
            self.close()  # never leave the files locked (Windows)
            raise

    def _open(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.state_path, isolation_level=None, timeout=30, check_same_thread=False)
        try:
            con.execute(f"ATTACH DATABASE ? AS {CATALOG}", (str(self.catalog_path),))
            _connection_pragmas(con)
        except BaseException:
            con.close()
            raise
        self._local.con = con
        with self._lock:
            self._all.append(con)
        return con

    def connect(self) -> sqlite3.Connection:
        """This thread's connection (made on first use)."""
        con = getattr(self._local, "con", None)
        return con if con is not None else self._open()

    @property
    def con(self) -> sqlite3.Connection:
        return self.connect()

    @contextlib.contextmanager
    def transaction(self, immediate: bool = True) -> Iterator[sqlite3.Connection]:
        con = self.connect()
        con.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
        try:
            yield con
        except BaseException:
            con.execute("ROLLBACK")
            raise
        con.execute("COMMIT")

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
