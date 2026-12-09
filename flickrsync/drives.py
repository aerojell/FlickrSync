"""Known external drives and their file lists, shared between computers
(PLAN.md -> *Regular sharing between computers*, spec 11.7).

* :class:`KnownDrives` (``shared/drives/<computer>.jsonl``): which external drives this computer
  has seen (by volume ID, never by letter), the folders on them and their mode, and upload-once
  results. One line per change; once over half the lines are outdated the file is rewritten in
  one step with the latest state only. Other computers read it to suggest folders when the same
  drive is plugged in there. **Nothing is added automatically.**
* :class:`DriveIndexes` (``FlickrSync/drive-index/<volume>/<computer>.fsdb.gz``): a compressed file
  list of one drive, so a drive that moves to another computer (or another app) needn't be read
  again from scratch. Written only when the drive's files changed (at most once a week, plus once
  when it is unplugged), only if no other computer's copy is newer, and one current copy per
  drive is kept. Online-only in Google Drive, so it is downloaded only when needed.
"""
import contextlib
import functools
import gzip
import os
import secrets
import shutil
import sqlite3
import threading
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Optional, Tuple

from cedarwoodcommon import files
from flickrcommon.exchange import valid_computer_id
from flickrsync import config
from flickrsync.db import MODE, STATUS, Database
from flickrsync.scanner import Limits, classify

DRIVES_DIR = "drives"
INDEX_DIR = "drive-index"
INDEX_SUFFIX = ".fsdb.gz"
INDEX_MIN_INTERVAL = 7 * 24 * 3600  # weekly (decision #77)
INDEX_USER_VERSION = 1
COMPACT_MIN_LINES = 20
MODE_NAMES = {MODE.WATCHED: "watched", MODE.ONCE: "once"}
_MODE_CODES = {v: k for k, v in MODE_NAMES.items()}
INDEX_SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE files (
  path   TEXT PRIMARY KEY,
  size   INTEGER NOT NULL,
  mtime  INTEGER NOT NULL,
  kind   INTEGER NOT NULL,
  taken  INTEGER,
  width  INTEGER, height INTEGER,
  sha1   BLOB
) WITHOUT ROWID;
"""


def _valid_vol(vol: object) -> bool:
    return isinstance(vol, str) and 0 < len(vol) <= 64 and "/" not in vol and "\\" not in vol


def _valid_path(path: object) -> bool:
    """A folder's path from the volume root ('' for the root itself): '/' separators, relative, no '..'."""
    if not isinstance(path, str) or "\\" in path or path.startswith("/") or len(path) > 1024:
        return False
    return path == "" or not any(p in ("", ".", "..") for p in path.split("/"))


def _uint(v: object) -> Optional[int]:
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


# --------------------------------------------------------------------------- known drives


@dataclass
class KnownFolder:
    path: str  #: from the volume root
    mode: int  #: ``db.MODE``
    completed_t: Optional[int] = None  #: upload once: when it completed
    rescan_t: Optional[int] = None
    rescan_new: Optional[int] = None
    computers: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)  #: upload once: tags for new uploads (decision #112)
    tags_t: Optional[int] = None  #: when they were last changed
    tags_by: Optional[str] = None  #: the computer whose tags these are, once several files are merged


@dataclass
class KnownDrive:
    vol: str
    label: str = ""
    folders: Dict[str, KnownFolder] = field(default_factory=dict)
    computers: List[str] = field(default_factory=list)


def _fold(records: Iterable[dict]) -> Dict[str, KnownDrive]:
    """The latest state from a sequence of lines (later lines win)."""
    state: Dict[str, KnownDrive] = {}
    for r in records:
        vol, e = r.get("vol"), r.get("e")
        if not _valid_vol(vol):
            continue
        drive = state.setdefault(vol, KnownDrive(vol))
        if e == "drive":
            if isinstance(r.get("label"), str):
                drive.label = r["label"][:100]
            continue
        path = r.get("path")
        if not _valid_path(path):
            continue
        if e == "folder" and r.get("mode") in _MODE_CODES:
            old = drive.folders.get(path)
            tags, tags_t = (list(old.tags), old.tags_t) if old else ([], None)
            if _uint(r.get("tags_t")) is not None and config.valid_tags(r.get("tags")):
                tags, tags_t = list(r["tags"]), r["tags_t"]
            drive.folders[path] = KnownFolder(path, _MODE_CODES[r["mode"]],
                                              old.completed_t if old else None, old.rescan_t if old else None,
                                              old.rescan_new if old else None, tags=tags, tags_t=tags_t)
        elif e == "gone":
            drive.folders.pop(path, None)
        elif e == "done" and path in drive.folders:
            f = drive.folders[path]
            f.completed_t = _uint(r.get("completed_t")) or f.completed_t
            f.rescan_t = _uint(r.get("rescan_t")) if "rescan_t" in r else f.rescan_t
            f.rescan_new = _uint(r.get("rescan_new")) if "rescan_new" in r else f.rescan_new
    return state


def _state_lines(state: Dict[str, KnownDrive], t: int) -> List[dict]:
    out: List[dict] = []
    for vol in sorted(state):
        d = state[vol]
        out.append({"v": 1, "t": t, "e": "drive", "vol": vol, "label": d.label})
        for path in sorted(d.folders):
            f = d.folders[path]
            line = {"v": 1, "t": t, "e": "folder", "vol": vol, "path": path, "mode": MODE_NAMES[f.mode]}
            if f.tags_t is not None:
                line["tags"], line["tags_t"] = f.tags, f.tags_t
            out.append(line)
            if f.completed_t or f.rescan_t is not None:
                rec = {"v": 1, "t": t, "e": "done", "vol": vol, "path": path}
                if f.completed_t:
                    rec["completed_t"] = f.completed_t
                if f.rescan_t is not None:
                    rec["rescan_t"] = f.rescan_t
                if f.rescan_new is not None:
                    rec["rescan_new"] = f.rescan_new
                out.append(rec)
    return out


def _take_tags(into: KnownFolder, f: KnownFolder, who: str) -> None:
    """Keep the tags that were changed last; a tie goes to the higher computer ID, so every computer agrees."""
    if f.tags_t is not None and (f.tags_t, who) > (into.tags_t or 0, into.tags_by or ""):
        into.tags, into.tags_t, into.tags_by = list(f.tags), f.tags_t, who


#: Held while this computer's own list is written: the drives job and a Remove on the dashboard share the file.
WRITE_LOCK = threading.RLock()


def _locked(method):
    @functools.wraps(method)
    def run(*args, **kw):
        with WRITE_LOCK:
            return method(*args, **kw)
    return run


class KnownDrives:
    def __init__(self, shared: Path, me: str):
        if not valid_computer_id(me):
            raise ValueError("bad computer ID")
        self.dir, self.me = Path(shared) / DRIVES_DIR, me
        self.path = self.dir / f"{me}.jsonl"

    def _mine(self) -> Tuple[Dict[str, KnownDrive], int]:
        recs = files.JsonlCursor().read_all(self.path)
        return _fold(recs), len(recs)

    def mine(self) -> Dict[str, KnownDrive]:
        return self._mine()[0]

    # ---- writing (one line per change; nothing when nothing changed)

    @_locked
    def note_drive(self, vol: str, label: str, now: int) -> bool:
        if not _valid_vol(vol):
            raise ValueError("bad volume ID")
        state, _ = self._mine()
        if vol in state and state[vol].label == label[:100]:
            return False
        files.append_jsonl(self.path, {"v": 1, "t": now, "e": "drive", "vol": vol, "label": label[:100]})
        return True

    @_locked
    def add_folder(self, vol: str, path: str, mode: int, now: int, tags: Optional[List[str]] = None,
                   tags_t: Optional[int] = None) -> bool:
        """Note a folder, its mode and (upload once) its tags with the time they were last changed. Nothing is
        written when nothing changed."""
        if not _valid_vol(vol) or not _valid_path(path) or mode not in MODE_NAMES:
            raise ValueError("bad folder")
        tags = list(tags or [])
        if tags_t is not None and not config.valid_tags(tags):
            raise ValueError("bad tags")
        known = self.mine().get(vol)
        have = known.folders.get(path) if known else None
        if have is not None and have.mode == mode and (tags_t is None or (have.tags_t == tags_t and have.tags == tags)):
            return False
        line = {"v": 1, "t": now, "e": "folder", "vol": vol, "path": path, "mode": MODE_NAMES[mode]}
        if tags_t is not None:
            line["tags"], line["tags_t"] = tags, int(tags_t)
        files.append_jsonl(self.path, line)
        return True

    @_locked
    def remove_folder(self, vol: str, path: str, now: int) -> bool:
        known = self.mine().get(vol)
        if not known or path not in known.folders:
            return False
        files.append_jsonl(self.path, {"v": 1, "t": now, "e": "gone", "vol": vol, "path": path})
        return True

    @_locked
    def record_result(self, vol: str, path: str, now: int, *, completed_t: Optional[int] = None,
                      rescan_t: Optional[int] = None, rescan_new: Optional[int] = None) -> bool:
        """An upload-once folder completed, or was rescanned. Needs the folder to be known."""
        known = self.mine().get(vol)
        if not known or path not in known.folders:
            return False
        rec = {"v": 1, "t": now, "e": "done", "vol": vol, "path": path}
        for k, v in (("completed_t", completed_t), ("rescan_t", rescan_t), ("rescan_new", rescan_new)):
            if v is not None:
                rec[k] = int(v)
        files.append_jsonl(self.path, rec)
        return True

    @_locked
    def compact(self, now: int) -> bool:
        """Rewrite the file with only the latest state once over half its lines are outdated."""
        state, lines = self._mine()
        current = _state_lines(state, now)
        if lines < COMPACT_MIN_LINES or lines < 2 * len(current):
            return False
        data = b"".join(files.dumps_json(r) + b"\n" for r in current)
        files.atomic_write_bytes(self.path, data)
        return True

    # ---- reading the other computers'

    def others(self) -> Dict[str, KnownDrive]:
        """What the other computers know, merged by volume ID: the drive's label and, for each
        folder, the most advanced upload-once result any of them has."""
        merged: Dict[str, KnownDrive] = {}
        self.unreadable = False  #: a file was held by another program, so this answer is short
        for p in files.list_files(self.dir, (".jsonl",)):
            if not p.name.endswith(".jsonl") or not valid_computer_id(p.stem) or p.stem == self.me:
                continue
            cursor = files.JsonlCursor()
            records = list(cursor.read_all(p))
            self.unreadable = self.unreadable or cursor.stats.unreadable
            for vol, d in _fold(records).items():
                m = merged.setdefault(vol, KnownDrive(vol))
                m.label = m.label or d.label
                m.computers.append(p.stem)
                for path, f in d.folders.items():
                    cur = m.folders.get(path)
                    if cur is None:
                        cur = m.folders[path] = KnownFolder(path, f.mode, f.completed_t, f.rescan_t, f.rescan_new,
                                                            [p.stem])
                        _take_tags(cur, f, p.stem)
                        continue
                    cur.computers.append(p.stem)
                    _take_tags(cur, f, p.stem)
                    if (f.completed_t or 0) > (cur.completed_t or 0):
                        cur.completed_t, cur.rescan_t, cur.rescan_new, cur.mode = (
                            f.completed_t, f.rescan_t, f.rescan_new, f.mode)
        return merged

    def suggestions(self, vol: str) -> List[KnownFolder]:
        """Folders other computers watch (or upload once) on this drive that this computer doesn't."""
        have = self.mine().get(vol)
        mine = set(have.folders) if have else set()
        known = self.others().get(vol)
        return [f for p, f in sorted(known.folders.items()) if p not in mine] if known else []


# --------------------------------------------------------------------------- drive file lists


class DriveIndexes:
    def __init__(self, folder: Path, me: str, workdir: Path):
        """``folder`` is the ``FlickrSync`` folder in Google Drive."""
        if not valid_computer_id(me):
            raise ValueError("bad computer ID")
        self.base, self.me, self.workdir = Path(folder) / INDEX_DIR, me, Path(workdir)

    def mine(self, vol: str) -> Path:
        return self.base / vol / f"{self.me}{INDEX_SUFFIX}"

    def copies(self, vol: str) -> List[Path]:
        """Every computer's copy for this drive."""
        out = []
        for p in files.list_files(self.base / vol, (INDEX_SUFFIX,)):
            if valid_computer_id(p.name[: -len(INDEX_SUFFIX)]):
                out.append(p)
        return out

    def _modified(self, p: Path) -> float:
        return p.stat().st_mtime  # known without downloading an online-only file

    # ---- writing

    def signature(self, database: Database, vol: str) -> str:
        """Cheap summary of the drive's files in the index: changes when any file is added,
        removed or changed."""
        n, size, mtime = database.con.execute(
            "SELECT count(*), coalesce(sum(f.size), 0), coalesce(sum(f.mtime), 0) FROM files f "
            "JOIN dirs d ON d.id = f.dir_id JOIN folders fo ON fo.id = d.folder_id WHERE fo.vol = ? AND fo.mode != ?",
            (vol, MODE.REQUESTED)).fetchone()
        return f"{n}:{size}:{mtime}"

    def write_due(self, database: Database, vol: str, now: int, *, unplugging: bool = False) -> bool:
        """Only if the files changed since our last copy, at most weekly (but once more when the drive
        is unplugged), and only if no other computer's copy is newer than what we know of the drive."""
        sig = self.signature(database, vol)
        if sig.startswith("0:"):
            return False
        last = (database.get_state(f"driveindex:{vol}") or "").split("|")
        if len(last) == 2 and last[0] == sig:
            return False
        if len(last) == 2 and not unplugging and now - int(last[1]) < INDEX_MIN_INTERVAL:
            return False
        scanned = database.con.execute("SELECT max(scan_t) FROM folders WHERE vol = ? AND mode != ?",
            (vol, MODE.REQUESTED)).fetchone()[0] or 0
        theirs = [self._modified(p) for p in self.copies(vol) if p != self.mine(vol)]
        return not theirs or max(theirs) < scanned

    def write(self, database: Database, vol: str, label: str, prefixes: Dict[int, str], now: int) -> int:
        """Write our copy. ``prefixes`` maps each folder ID on this drive to its path from the volume
        root. Returns the number of files listed. Built locally, compressed straight into a temporary
        file next to the destination, then renamed."""
        if not prefixes:
            return 0
        self.workdir.mkdir(parents=True, exist_ok=True)
        tmp = self.workdir / f"~index.{secrets.token_hex(4)}.tmp"
        n = 0
        try:
            con = sqlite3.connect(tmp)
            try:
                con.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;" + INDEX_SCHEMA)
                con.execute(f"PRAGMA user_version = {INDEX_USER_VERSION}")
                con.executemany("INSERT INTO meta VALUES (?,?)", [("vol", vol), ("label", label),
                                                                  ("written_by", self.me), ("written_t", str(now))])
                marks = ",".join("?" * len(prefixes))
                cur = database.con.execute(
                    "SELECT d.folder_id, d.path, f.name, f.size, f.mtime, f.kind, f.taken, f.width, f.height, f.sha1 "
                    f"FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.folder_id IN ({marks})", list(prefixes))
                batch = []
                for fid, sub, name, size, mtime, kind, taken, w, h, sha1 in cur:
                    parts = [x for x in (prefixes[fid], sub, name) if x]
                    batch.append(("/".join(parts), size, mtime, 2 if kind is None else kind, taken, w, h, sha1))
                    if len(batch) >= 2000:
                        con.executemany("INSERT OR REPLACE INTO files VALUES (?,?,?,?,?,?,?,?)", batch)
                        n += len(batch)
                        batch = []
                if batch:
                    con.executemany("INSERT OR REPLACE INTO files VALUES (?,?,?,?,?,?,?,?)", batch)
                    n += len(batch)
                con.commit()
                con.execute("VACUUM")
            finally:
                con.close()
            with open(tmp, "rb") as src, files.atomic_writer(self.mine(vol)) as raw:
                with gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz:
                    shutil.copyfileobj(src, gz, 1 << 16)
        finally:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
        database.set_state(f"driveindex:{vol}", f"{self.signature(database, vol)}|{now}")
        return n

    def drop_superseded(self, vol: str) -> bool:
        """Delete our copy once another computer's is newer (one current copy per drive)."""
        mine = self.mine(vol)
        if not mine.exists():
            return False
        mt = self._modified(mine)
        if any(self._modified(p) > mt for p in self.copies(vol) if p != mine):
            with contextlib.suppress(OSError):
                os.unlink(mine)
                return True
        return False

    # ---- reading

    def newest(self, vol: str) -> Optional[Path]:
        copies = self.copies(vol)
        return max(copies, key=self._modified) if copies else None

    @contextlib.contextmanager
    def open(self, path: Path) -> Iterator[sqlite3.Connection]:
        """Decompress a copy into the local work folder, open it read-only, delete it afterwards."""
        self.workdir.mkdir(parents=True, exist_ok=True)
        local = self.workdir / f"~index-read.{secrets.token_hex(4)}.tmp"
        con = None
        try:
            try:
                files.gunzip_file(path, local)
                con = sqlite3.connect(f"{local.resolve().as_uri()}?mode=ro", uri=True)
                version = con.execute("PRAGMA user_version").fetchone()[0]
                tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            except (OSError, EOFError, zlib.error, sqlite3.Error) as exc:
                raise ValueError(f"damaged drive list: {exc}") from exc
            if version != INDEX_USER_VERSION or not {"meta", "files"} <= tables:
                raise ValueError("not a drive list this version understands")
            yield con
        finally:
            if con is not None:
                con.close()
            with contextlib.suppress(OSError):
                os.unlink(local)


def prefill(database: Database, folder_id: int, prefix: str, con: sqlite3.Connection, now: int,
            limits: Limits = Limits()) -> int:
    """Before a folder's **first** scan: record the files another computer listed, with their dates,
    sizes and fingerprints, as waiting to be checked. The scan then keeps every row whose size and
    modified time still match and reads only what differs, so each file is classified here with this
    computer's own limits (empty, too large, a type turned off), not the other computer's. Returns the
    number of files recorded."""
    row = database.con.execute("SELECT scan_t FROM folders WHERE id = ?", (folder_id,)).fetchone()
    if row is None or row[0] is not None:
        return 0
    head = prefix + "/" if prefix else ""
    n = 0
    cur = con.execute("SELECT path, size, mtime, kind, taken, width, height, sha1 FROM files WHERE kind IN (0, 1)")
    with database.transaction() as db:
        dirs: Dict[str, int] = {}
        for path, size, mtime, kind, taken, w, h, sha1 in cur:
            if head and not path.startswith(head):
                continue
            inner = path[len(head):]
            sub, _, name = inner.rpartition("/")
            if not name or not _valid_path(sub):
                continue
            sorted_out = classify(name, size, limits)
            if sorted_out is None or sorted_out[0] != kind:
                continue  # not a photo or video here, or the other computer filed it differently
            _kind, status, reason = sorted_out
            if status != STATUS.PENDING:
                continue  # the scan files these itself; a row for a file that isn't here would reach the skip log
            if sub not in dirs:
                found = db.execute("SELECT id FROM dirs WHERE folder_id = ? AND path = ?", (folder_id, sub)).fetchone()
                dirs[sub] = found[0] if found else db.execute(
                    "INSERT INTO dirs (folder_id, path, mtime) VALUES (?, ?, NULL)", (folder_id, sub)).lastrowid
            n += db.execute(
                "INSERT OR IGNORE INTO files (dir_id, name, size, mtime, kind, taken, width, height, sha1, status, "
                "status_t, reason) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (dirs[sub], name, size, mtime, kind, taken, w, h, sha1 if isinstance(sha1, bytes) and len(sha1) == 20 else None,
                 status, now, reason)).rowcount
    return n
