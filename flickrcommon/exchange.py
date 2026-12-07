"""Readers and writers for FlickrSync's published formats (spec/v1 sections 4 and 5).

* the upload history (ledger), Review decisions and heartbeats that FlickrSync
  writes under ``FlickrSync/shared/``
* the library snapshot: a gzip-compressed SQLite database with the library,
  tombstones (deleted items) and aliases (earlier dates and titles)
* the ``deleted…`` and ``edited…`` files other Flickr apps write under
  ``CedarwoodApps/<app>/``

Every parser returns ``None`` for a line it can't trust (missing or wrongly
typed fields, an unknown ``e``), so callers just skip it: other apps' files
can only ever make FlickrSync upload less.

Flickr item IDs are strings in JSON and integers here and in SQLite.
Fingerprints are 20-byte ``bytes``. Dates taken are wall-clock seconds
(:func:`cedarwoodcommon.files.taken_to_seconds`).

Contains no Flickr method names. Standard library only; Python 3.10+.
"""
from __future__ import annotations

import contextlib
import gzip
import os
import re
import secrets
import shutil
import sqlite3
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Iterable, Iterator, List, Mapping, Optional, Sequence, Tuple, TypeVar

from cedarwoodcommon import files

# --------------------------------------------------------------------------- names and constants

SHARED = "shared"
LEDGER_DIR = "ledger"
DECISIONS_DIR = "decisions"
COMPUTERS_DIR = "computers"
SNAPSHOTS_DIR = "snapshots"
SNAPSHOT_SUFFIX = "-latest.fsdb.gz"

#: Ledger events (4.2). Lines with any other ``e`` are ignored.
LEDGER_EVENTS = ("start", "done", "fail", "match")
#: How a ledger ``match`` was found (4.2); the same names as :mod:`flickrcommon.match` results.
MATCH_HOW = ("exact", "strong", "size", "heic", "video", "review")
#: Public decision events (4.3). Other values are FlickrSync-internal.
DECISION_EVENTS = ("same", "upload", "upload_again", "forget_computer", "restore_computer")
HEARTBEAT_STATUSES = ("running", "paused", "idle", "setup")
MEDIA = ("photo", "video")

_COMPUTER_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_ID_RE = re.compile(r"^[0-9]{1,19}$")
_FORMAT_RE = re.compile(r"^[a-z0-9]+$")
_NSID_RE = re.compile(r"^[0-9]+@N[0-9]{2}$")
_MAX_ID = (1 << 63) - 1  # SQLite INTEGER


def valid_computer_id(text: object) -> bool:
    return isinstance(text, str) and bool(_COMPUTER_RE.match(text))


def id_to_int(text: object) -> Optional[int]:
    """A Flickr item ID string -> int, or None if it isn't a string of digits."""
    if not isinstance(text, str) or not _ID_RE.match(text):
        return None
    n = int(text)
    return n if 0 < n <= _MAX_ID else None


def id_to_str(n: int) -> str:
    return str(n)


def media_code(media: str) -> int:
    """``photo`` -> 0, ``video`` -> 1 (the snapshot's encoding)."""
    return MEDIA.index(media)


def media_name(code: int) -> str:
    return MEDIA[code]


# --------------------------------------------------------------------------- small field checks


def _str(rec: Mapping, key: str) -> Optional[str]:
    v = rec.get(key)
    return v if isinstance(v, str) and v else None


def _text(rec: Mapping, key: str) -> Optional[str]:
    """Like :func:`_str`, but an empty string is a real value (titles)."""
    v = rec.get(key)
    return v if isinstance(v, str) else None


def _uint(rec: Mapping, key: str) -> Optional[int]:
    v = rec.get(key)
    return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= _MAX_ID else None


def _sha1(rec: Mapping, key: str = "sha1") -> Optional[bytes]:
    v = rec.get(key)
    if not isinstance(v, str):
        return None
    try:
        return files.hex_to_sha1(v)
    except ValueError:
        return None


def _taken(rec: Mapping, key: str) -> Optional[int]:
    v = rec.get(key)
    if not isinstance(v, str):
        return None
    try:
        return files.taken_to_seconds(v)
    except ValueError:
        return None


def _rel_path(path: Optional[str]) -> Optional[str]:
    if not path or "\\" in path or path.startswith("/"):
        return None
    return path


# --------------------------------------------------------------------------- ledger (4.2)


@dataclass(frozen=True)
class LedgerLine:
    t: int
    e: str
    sha1: bytes
    computer: str
    kind: str
    size: int
    root: str
    vol: str
    path: str
    id: Optional[int] = None  #: for ``done`` and ``match``
    how: Optional[str] = None  #: for ``match``
    conv: Optional[str] = None
    err: Optional[str] = None  #: for ``fail``

    def to_json(self) -> dict:
        """The line as written to the ledger. Raises ValueError if it breaks the spec."""
        rec = {"v": 1, "t": self.t, "e": self.e, "sha1": files.sha1_to_hex(self.sha1), "computer": self.computer,
               "kind": self.kind, "size": self.size, "root": self.root, "vol": self.vol, "path": self.path}
        if self.id is not None:
            rec["id"] = id_to_str(self.id)
        for key in ("how", "conv", "err"):
            value = getattr(self, key)
            if value is not None:
                rec[key] = value
        if parse_ledger(rec) != self:
            raise ValueError(f"not a valid ledger line: {rec!r}")
        return rec


def parse_ledger(rec: Mapping) -> Optional[LedgerLine]:
    """A ledger line, or None if it's an unknown event or misses a required field."""
    e = rec.get("e")
    if e not in LEDGER_EVENTS:
        return None
    t, size = _uint(rec, "t"), _uint(rec, "size")
    sha1, computer, kind = _sha1(rec), _str(rec, "computer"), rec.get("kind")
    root, vol, path = _str(rec, "root"), _str(rec, "vol"), _rel_path(_str(rec, "path"))
    if None in (t, size, sha1, root, vol, path) or kind not in MEDIA or not valid_computer_id(computer):
        return None
    item = id_to_int(rec.get("id")) if "id" in rec else None
    how = rec.get("how")
    if how is not None and how not in MATCH_HOW:
        return None
    err = rec.get("err")
    if err is not None and not isinstance(err, str):
        return None
    conv = _str(rec, "conv")
    if e in ("done", "match") and item is None:
        return None
    if e == "match" and how is None:
        return None
    if e == "fail" and err is None:
        return None
    return LedgerLine(t, e, sha1, computer, kind, size, root, vol, path, item, how, conv, err)


# --------------------------------------------------------------------------- decisions (4.3)


@dataclass(frozen=True)
class Decision:
    t: int
    e: str
    computer: str  #: the computer that wrote the line
    sha1: Optional[bytes] = None
    id: Optional[int] = None
    forget: Optional[str] = None  #: for ``forget_computer``: the hidden computer (v1.4)
    restore: Optional[str] = None  #: for ``restore_computer``: the computer shown again (v1.8)

    def to_json(self) -> dict:
        rec: dict = {"v": 1, "t": self.t, "e": self.e, "computer": self.computer}
        if self.sha1 is not None:
            rec["sha1"] = files.sha1_to_hex(self.sha1)
        if self.id is not None:
            rec["id"] = id_to_str(self.id)
        if self.forget is not None:
            rec["forget"] = self.forget
        if self.restore is not None:
            rec["restore"] = self.restore
        if parse_decision(rec) != self:
            raise ValueError(f"not a valid decision line: {rec!r}")
        return rec


def parse_decision(rec: Mapping) -> Optional[Decision]:
    """A public decision line, or None (internal ``e`` values, missing fields)."""
    e = rec.get("e")
    if e not in DECISION_EVENTS:
        return None
    t, computer = _uint(rec, "t"), rec.get("computer")
    if t is None or not valid_computer_id(computer):
        return None
    if e == "forget_computer":
        forget = rec.get("forget")
        return Decision(t, e, computer, forget=forget) if valid_computer_id(forget) else None
    if e == "restore_computer":
        restore = rec.get("restore")
        return Decision(t, e, computer, restore=restore) if valid_computer_id(restore) else None
    sha1 = _sha1(rec)
    if sha1 is None:
        return None
    if e == "upload":
        return Decision(t, e, computer, sha1)
    item = id_to_int(rec.get("id"))
    return Decision(t, e, computer, sha1, item) if item is not None else None


# --------------------------------------------------------------------------- heartbeats (4.1)


@dataclass(frozen=True)
class Heartbeat:
    id: str
    name: str
    last_seen_t: int
    status: str
    app_version: str
    account_nsid: Optional[str] = None  #: absent while the computer is in setup

    def online(self, now: int) -> bool:
        """Online means seen in the last 10 minutes (4.1)."""
        return now - self.last_seen_t < 600

    def contract_fields(self) -> dict:
        """The contract part of a heartbeat; FlickrSync adds its own fields to this."""
        rec = {"v": 1, "id": self.id, "name": self.name, "last_seen_t": self.last_seen_t,
               "status": self.status, "app_version": self.app_version}
        if self.account_nsid is not None:
            rec["account_nsid"] = self.account_nsid
        if parse_heartbeat(rec) != self:
            raise ValueError(f"not a valid heartbeat: {rec!r}")
        return rec


def parse_heartbeat(rec: Mapping) -> Optional[Heartbeat]:
    hid, name, seen = rec.get("id"), _str(rec, "name"), _uint(rec, "last_seen_t")
    status, version, nsid = rec.get("status"), _str(rec, "app_version"), rec.get("account_nsid")
    if not valid_computer_id(hid) or None in (name, seen, version) or status not in HEARTBEAT_STATUSES:
        return None
    if nsid is not None and not (isinstance(nsid, str) and _NSID_RE.match(nsid)):
        return None
    return Heartbeat(hid, name, seen, status, version, nsid)


def read_heartbeats(shared: Path) -> Tuple[List[Heartbeat], List[Tuple[str, str]]]:
    """All heartbeats in ``shared/computers/``.

    Returns ``(heartbeats, problems)``; ``problems`` lists ``(file name, status)``
    for files that couldn't be used (``invalid``, ``newer``, ``unreadable``, or
    ``mismatch`` when the ID inside differs from the file name).
    """
    good, problems = [], []
    for p in files.list_files(Path(shared) / COMPUTERS_DIR, (".json",)):
        obj, status = files.read_json(p)
        if obj is None:
            problems.append((p.name, status))
            continue
        hb = parse_heartbeat(obj)
        if hb is None:
            problems.append((p.name, files.JSON_INVALID))
        elif hb.id != p.stem:
            problems.append((p.name, "mismatch"))
        else:
            good.append(hb)
    return good, problems


# --------------------------------------------------------------------------- other apps' files (5.2, 5.3)


@dataclass(frozen=True)
class DeletedItem:
    t: int
    id: int
    media: Optional[str] = None
    taken: Optional[int] = None
    w: Optional[int] = None
    h: Optional[int] = None
    format: Optional[str] = None
    title: Optional[str] = None
    size: Optional[int] = None
    sha1: Optional[bytes] = None
    reason: Optional[str] = None
    kept: Optional[int] = None


def parse_deleted(rec: Mapping) -> Optional[DeletedItem]:
    """A ``deleted….jsonl`` line. Only ``t`` and ``id`` are required; a
    recommended field with a wrong type is dropped, not fatal."""
    t, item = _uint(rec, "t"), id_to_int(rec.get("id"))
    if t is None or item is None:
        return None
    media = rec.get("media") if rec.get("media") in MEDIA else None
    fmt = rec.get("format") if isinstance(rec.get("format"), str) and _FORMAT_RE.match(rec["format"]) else None
    return DeletedItem(t, item, media, _taken(rec, "taken"), _uint(rec, "w"), _uint(rec, "h"), fmt,
                       _text(rec, "title"), _uint(rec, "size"), _sha1(rec), _text(rec, "reason"),
                       id_to_int(rec.get("kept")))


@dataclass(frozen=True)
class EditedItem:
    t: int
    id: int
    field: str  #: ``taken`` or ``title``
    old: object  #: wall-clock seconds for ``taken``, a string for ``title``
    new: object


def parse_edited(rec: Mapping) -> Optional[EditedItem]:
    t, item, field = _uint(rec, "t"), id_to_int(rec.get("id")), rec.get("field")
    if t is None or item is None:
        return None
    if field == "taken":
        old, new = _taken(rec, "old"), _taken(rec, "new")
    elif field == "title":
        old, new = _text(rec, "old"), _text(rec, "new")
    else:
        return None
    if old is None or new is None:
        return None
    return EditedItem(t, item, field, old, new)


# --------------------------------------------------------------------------- paths


def ledger_folder(shared: Path, computer: str) -> Path:
    return Path(shared) / LEDGER_DIR / computer


def ledger_file(shared: Path, computer: str, t: int) -> Path:
    """The month file a line with time ``t`` belongs in (UTC month)."""
    return ledger_folder(shared, computer) / f"{files.utc_month(t)}.jsonl"


def decisions_file(shared: Path, computer: str) -> Path:
    return Path(shared) / DECISIONS_DIR / f"{computer}.jsonl"


def heartbeat_file(shared: Path, computer: str) -> Path:
    return Path(shared) / COMPUTERS_DIR / f"{computer}.json"


def snapshot_file(shared: Path, computer: str) -> Path:
    return Path(shared) / SNAPSHOTS_DIR / f"{computer}{SNAPSHOT_SUFFIX}"


# --------------------------------------------------------------------------- writers (FlickrSync's own files)


class LedgerWriter:
    """Appends to this computer's monthly ledger files. One writer per computer."""

    def __init__(self, shared: Path, computer: str):
        if not valid_computer_id(computer):
            raise ValueError("bad computer ID")
        self.shared, self.computer = Path(shared), computer

    def append(self, lines: Iterable[LedgerLine]) -> None:
        by_file: Dict[Path, list] = {}
        for line in lines:
            if line.computer != self.computer:
                raise ValueError("a computer writes only its own ledger lines")
            by_file.setdefault(ledger_file(self.shared, self.computer, line.t), []).append(line.to_json())
        for path, recs in by_file.items():
            files.append_jsonl(path, recs)


class DecisionWriter:
    def __init__(self, shared: Path, computer: str):
        if not valid_computer_id(computer):
            raise ValueError("bad computer ID")
        self.path = decisions_file(shared, computer)
        self.computer = computer

    def append(self, decisions: Iterable[Decision]) -> None:
        recs = []
        for d in decisions:
            if d.computer != self.computer:
                raise ValueError("a computer writes only its own decision lines")
            recs.append(d.to_json())
        files.append_jsonl(self.path, recs)


# --------------------------------------------------------------------------- incremental reading of many files

T = TypeVar("T")


class FolderReader:
    """Reads new lines from a set of JSON Lines files, remembering a byte
    position per file.

    Positions are keyed by the file's name without ``.gz`` (relative to the
    reader's base folder), so a month file that its owner later gzips carries
    on where it left off. ``positions`` is a plain dict the caller can store
    and pass back after a restart; it holds one entry per file seen.

    ``parse`` turns a raw record into a value, or None to skip it;
    ``skipped`` counts the records it refused (unknown ``e``, bad fields).
    """

    def __init__(self, base: Path, parse: Callable[[Mapping], Optional[T]], positions: Optional[Dict[str, int]] = None,
                 max_v: int = 1):
        self.base = Path(base)
        self.parse = parse
        self.positions: Dict[str, int] = dict(positions or {})
        self.max_v = max_v
        self.stats = files.ReadStats()
        self.skipped = 0

    def _key(self, path: Path) -> str:
        rel = path.relative_to(self.base).as_posix()
        return files.logical_name(rel)

    def read(self, paths: Sequence[Path], limit: Optional[int] = None) -> Iterator[Tuple[str, T]]:
        """Yield ``(key, value)`` for new valid lines in ``paths``, in order,
        at most ``limit`` of them. Positions advance as values are yielded."""
        count = 0
        for path in paths:
            key = self._key(path)
            for rec, end in files.iter_jsonl(path, self.positions.get(key, 0), max_v=self.max_v, stats=self.stats):
                self.positions[key] = end
                value = self.parse(rec)
                if value is None:
                    self.skipped += 1
                    continue
                yield key, value
                count += 1
                if limit is not None and count >= limit:
                    return


def ledger_paths(shared: Path, exclude: Sequence[str] = ()) -> List[Path]:
    """Every computer's ledger month files, oldest month first per computer.

    ``exclude`` lists computer IDs to leave out (normally this computer).
    Folders with invalid names and ignored files are skipped.
    """
    root = Path(shared) / LEDGER_DIR
    try:
        folders = sorted(e.name for e in os.scandir(root) if e.is_dir())
    except (FileNotFoundError, NotADirectoryError):
        return []
    out: List[Path] = []
    for name in folders:
        if name in exclude or not valid_computer_id(name) or files.is_ignored_name(name):
            continue
        out.extend(p for p in files.list_files(root / name) if re.match(r"^\d{4}-\d{2}\.jsonl(\.gz)?$", p.name))
    return out


def decision_paths(shared: Path, exclude: Sequence[str] = ()) -> List[Path]:
    out = []
    for p in files.list_files(Path(shared) / DECISIONS_DIR, (".jsonl",)):
        if p.name.endswith(".jsonl") and valid_computer_id(p.stem) and p.stem not in exclude:
            out.append(p)
    return out


class LedgerReader(FolderReader):
    """Reads every computer's ledger. Keys look like ``<computer>/<YYYY-MM>.jsonl``.
    A line whose ``computer`` differs from its folder is refused (one writer per file)."""

    def __init__(self, shared: Path, positions: Optional[Dict[str, int]] = None):
        super().__init__(Path(shared) / LEDGER_DIR, self._parse_in_folder, positions)
        self._folder = ""

    def _key(self, path: Path) -> str:
        key = super()._key(path)
        self._folder = key.split("/", 1)[0]
        return key

    def _parse_in_folder(self, rec: Mapping) -> Optional[LedgerLine]:
        line = parse_ledger(rec)
        return line if line is not None and line.computer == self._folder else None


class DecisionReader(FolderReader):
    """Reads every computer's public decisions. Keys are ``<computer>.jsonl``."""

    def __init__(self, shared: Path, positions: Optional[Dict[str, int]] = None):
        super().__init__(Path(shared) / DECISIONS_DIR, self._parse_in_file, positions)
        self._writer = ""

    def _key(self, path: Path) -> str:
        key = super()._key(path)
        self._writer = key[: -len(".jsonl")]
        return key

    def _parse_in_file(self, rec: Mapping) -> Optional[Decision]:
        d = parse_decision(rec)
        return d if d is not None and d.computer == self._writer else None


# --------------------------------------------------------------------------- snapshot (4.4)

SNAPSHOT_USER_VERSION = 1
#: The snapshot's minor format, written to ``meta.format_minor``.
SNAPSHOT_FORMAT_MINOR = 7  #: 6: photos.secret (spec v1.7); 7: restore_computer decision lines (spec v1.8)
SNAPSHOT_META_KEYS = ("account_nsid", "written_by", "written_t", "watermark_t", "full_read_t", "format_minor")

#: The snapshot tables, exactly as in spec/v1/schemas/snapshot.sql (a contract test compares them).
SNAPSHOT_SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE photos (
  id INTEGER PRIMARY KEY, media INTEGER NOT NULL, taken INTEGER, taken_gran INTEGER, uploaded INTEGER NOT NULL,
  width INTEGER, height INTEGER, format TEXT, title TEXT, server TEXT, osecret TEXT, sha1 BLOB, by TEXT, secret TEXT
);
CREATE TABLE tombstones (
  id INTEGER PRIMARY KEY, deleted_t INTEGER NOT NULL, source TEXT NOT NULL,
  media INTEGER, taken INTEGER, width INTEGER, height INTEGER, format TEXT, title TEXT, size INTEGER, sha1 BLOB
);
CREATE TABLE aliases (id INTEGER NOT NULL, taken INTEGER, title TEXT, seen_t INTEGER NOT NULL);
"""

PHOTO_COLUMNS = ("id", "media", "taken", "taken_gran", "uploaded", "width", "height", "format", "title",
                 "server", "osecret", "sha1", "by", "secret")
TOMBSTONE_COLUMNS = ("id", "deleted_t", "source", "media", "taken", "width", "height", "format", "title", "size", "sha1")
ALIAS_COLUMNS = ("id", "taken", "title", "seen_t")

_BATCH = 2000


class SnapshotError(Exception):
    """The snapshot can't be used. ``newer`` is True when it's from a newer
    major format, which means this app needs updating (spec 7)."""

    def __init__(self, message: str, newer: bool = False):
        super().__init__(message)
        self.newer = newer


def original_url(server: str, item_id: int, osecret: str, fmt: str) -> str:
    """The original file's URL on Flickr's image server (4.4)."""
    return f"https://live.staticflickr.com/{server}/{item_id}_{osecret}_o.{fmt}"


def _insert(con: sqlite3.Connection, table: str, columns: Sequence[str], rows: Iterable[Sequence]) -> int:
    sql = f"INSERT INTO {table} ({','.join(columns)}) VALUES ({','.join('?' * len(columns))})"
    n, batch = 0, []
    for row in rows:
        if len(row) != len(columns):
            raise ValueError(f"{table} rows have {len(columns)} values")
        batch.append(tuple(row))
        if len(batch) >= _BATCH:
            con.executemany(sql, batch)
            n += len(batch)
            batch.clear()
    if batch:
        con.executemany(sql, batch)
        n += len(batch)
    return n


def write_snapshot(dest: Path, meta: Mapping[str, object], photos: Iterable[Sequence],
                   tombstones: Iterable[Sequence] = (), aliases: Iterable[Sequence] = (), *,
                   workdir: Path) -> Dict[str, int]:
    """Build a snapshot and replace ``dest`` with it in one step.

    Rows are taken from iterables in :data:`PHOTO_COLUMNS` (etc.) order, so the
    caller can stream them from its catalog in pages. The database is built in
    ``workdir`` (a local folder, never Google Drive), compressed straight into
    a temporary file next to ``dest``, then renamed. Returns row counts.
    """
    missing = [k for k in SNAPSHOT_META_KEYS if k not in meta and k != "format_minor"]
    if missing:
        raise ValueError(f"snapshot meta needs {missing}")
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    tmp = workdir / f"~snapshot.{secrets.token_hex(4)}.tmp"
    counts: Dict[str, int] = {}
    try:
        con = sqlite3.connect(tmp)
        try:
            con.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;" + SNAPSHOT_SCHEMA)
            con.execute(f"PRAGMA user_version = {SNAPSHOT_USER_VERSION}")
            full_meta = {"format_minor": SNAPSHOT_FORMAT_MINOR, **meta}
            _insert(con, "meta", ("key", "value"), ((k, str(v)) for k, v in full_meta.items()))
            counts["photos"] = _insert(con, "photos", PHOTO_COLUMNS, photos)
            counts["tombstones"] = _insert(con, "tombstones", TOMBSTONE_COLUMNS, tombstones)
            counts["aliases"] = _insert(con, "aliases", ALIAS_COLUMNS, aliases)
            con.commit()
            con.execute("VACUUM")
        finally:
            con.close()
        with open(tmp, "rb") as src, files.atomic_writer(dest) as raw:
            with gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz:
                shutil.copyfileobj(src, gz, 1 << 16)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
    return counts


@contextlib.contextmanager
def open_snapshot(path: Path, workdir: Path) -> Iterator[sqlite3.Connection]:
    """Decompress a snapshot into ``workdir``, open it read-only, and delete
    the copy afterwards (spec 4.4: never open it inside Google Drive).

    Raises :class:`SnapshotError` if the file is damaged, isn't a snapshot, or
    is from a newer major format.
    """
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    local = workdir / f"~snapshot-read.{secrets.token_hex(4)}.tmp"
    con = None
    try:
        try:
            files.gunzip_file(path, local)
        except FileNotFoundError:
            raise
        except (OSError, EOFError, zlib.error) as exc:  # zlib.error: a corrupt stream, not an OSError
            raise SnapshotError(f"damaged snapshot: {exc}") from exc
        try:
            con = sqlite3.connect(f"{local.resolve().as_uri()}?mode=ro", uri=True)
            version = con.execute("PRAGMA user_version").fetchone()[0]
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        except sqlite3.Error as exc:
            raise SnapshotError(f"not a snapshot: {exc}") from exc
        if version > SNAPSHOT_USER_VERSION:
            raise SnapshotError(f"snapshot format {version} is newer than this app knows", newer=True)
        if version != SNAPSHOT_USER_VERSION or not {"meta", "photos", "tombstones", "aliases"} <= tables:
            raise SnapshotError("not a snapshot")
        yield con
    finally:
        if con is not None:
            con.close()
        with contextlib.suppress(OSError):
            os.unlink(local)


def snapshot_meta(con: sqlite3.Connection) -> Dict[str, str]:
    return {k: v for k, v in con.execute("SELECT key, value FROM meta")}


def snapshot_paths(shared: Path) -> List[Path]:
    """Snapshot files in ``shared/snapshots/`` (ignored names skipped)."""
    out = []
    for p in files.list_files(Path(shared) / SNAPSHOTS_DIR, (SNAPSHOT_SUFFIX,)):
        if valid_computer_id(p.name[: -len(SNAPSHOT_SUFFIX)]):
            out.append(p)
    return out


def newest_snapshot(paths: Iterable[Path], workdir: Path,
                    account_nsid: Optional[str] = None) -> Tuple[Optional[Path], Dict[str, str]]:
    """The snapshot with the newest ``meta.written_t`` (4.4), and its meta.

    Snapshots that can't be read, or are for another account when
    ``account_nsid`` is given, are passed over. A snapshot from a newer major
    format raises :class:`SnapshotError` with ``newer=True``: the app must
    tell the user to update rather than quietly use an older one.
    Several snapshots exist only briefly, so opening each is acceptable.
    """
    best: Tuple[Optional[Path], Dict[str, str], int] = (None, {}, -1)
    for p in paths:
        try:
            with open_snapshot(p, workdir) as con:
                meta = snapshot_meta(con)
        except SnapshotError as exc:
            if exc.newer:
                raise
            continue
        except (OSError, sqlite3.Error):
            continue
        if account_nsid is not None and meta.get("account_nsid") != account_nsid:
            continue
        try:
            written = int(meta.get("written_t", ""))
        except ValueError:
            continue
        if written > best[2]:
            best = (p, meta, written)
    return best[0], best[1]


def iter_rows(con: sqlite3.Connection, table: str, columns: Sequence[str], page: int = 1000) -> Iterator[tuple]:
    """Rows of a snapshot table in ``id`` order, fetched in pages (flat memory)."""
    if table not in ("photos", "tombstones", "aliases"):
        raise ValueError(table)
    order = "id, seen_t" if table == "aliases" else "id"
    have = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}  # an older snapshot lacks newer columns
    select = ",".join(c if c in have else "NULL" for c in columns)
    cur = con.execute(f"SELECT {select} FROM {table} ORDER BY {order}")
    try:
        while True:
            rows = cur.fetchmany(page)
            if not rows:
                return
            yield from rows
    finally:
        cur.close()
