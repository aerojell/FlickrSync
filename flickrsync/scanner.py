"""Folder scanning (PLAN.md -> *Folders and drives*).

* **Quick rescan:** only subfolders whose modification time changed since the
  last scan are listed again. New, deleted and renamed files change their
  folder's time, so they're found. Subfolders that appeared are listed in full.
* **Full rescan:** every subfolder is listed. This also catches photos edited
  in place (they change the file's time, not the folder's). FAT drives always
  get full rescans, because their folder times aren't reliable.
* Only files whose size or modified time changed are touched. Local files are
  only listed and ``stat``-ed, never opened or modified (safety rule 4).
* Memory stays flat: one directory's listing at a time, subfolders found by an
  explicit stack, "seen" marks kept in a temporary SQLite table.
* A previously populated folder that looks empty, or whose drive stops
  answering, is treated as unplugged: its records are kept.
* Files modified in the last 2 minutes wait for the next scan, and their
  subfolder is listed again then even if its time hasn't changed.

The scanner only fills the file index (status "waiting to be checked", or
"skipped" for unsupported, empty and too-large files). Dates, dimensions and
fingerprints come later (matcher, uploader).

Standard library only; Python 3.14+.
"""
from __future__ import annotations

import json
import os
import sqlite3
import stat
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Deque, Dict, List, Optional, Sequence, Tuple

from cedarwoodcommon import volumes

from . import config
from .db import EVENT, KIND, LEVEL, MODE, REASON, STATUS, Database

TAGS_NEWS_DAYS = 7  #: how long a tag change made on another computer stays marked (decision #112)
MOVED_DAYS = 7  #: how long *Moved from J: to K:* stays on a folder's row (decision #239)
RECENT_SECONDS = 120  #: files newer than this wait for the next scan
PHOTO_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".gif", ".tif", ".tiff", ".heic", ".heif"})
VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".m4v", ".avi", ".wmv", ".mpg", ".mpeg", ".3gp", ".mts", ".m2ts"})
#: Camera RAW: recorded in the skip log as "Unsupported format".
RAW_EXTENSIONS = frozenset({".cr2", ".cr3", ".crw", ".nef", ".nrw", ".arw", ".srf", ".sr2", ".dng", ".raf",
                            ".orf", ".rw2", ".pef", ".srw", ".raw", ".3fr", ".erf", ".kdc", ".mrw", ".x3f"})
#: Subfolders never entered.
SKIP_DIRS = frozenset({"$recycle.bin", "system volume information", "@eadir", "lost+found"})
_CHUNK = 500


@dataclass(frozen=True)
class Limits:
    """Largest file sizes in bytes (settings ``max_photo_mb`` / ``max_video_mb``) and whether photos and
    videos are uploaded at all (``upload_photos`` / ``upload_videos``)."""
    photo: int = 200 << 20
    video: int = 1024 << 20
    photos: bool = True
    videos: bool = True

    @classmethod
    def from_settings(cls, settings) -> "Limits":
        return cls(settings.get("max_photo_mb") << 20, settings.get("max_video_mb") << 20,
                   bool(settings.get("upload_photos")), bool(settings.get("upload_videos")))


@dataclass
class ScanResult:
    status: str = "ok"  #: "ok", "offline" (nothing changed) or "stopped" (partly done)
    full: bool = False
    dirs_listed: int = 0
    new: int = 0
    changed: int = 0
    removed: int = 0
    waiting: int = 0  #: too recent, left for the next scan
    errors: int = 0


class FolderError(ValueError):
    """A folder can't be added (message is shown to the user)."""


# --------------------------------------------------------------------------- classification


def classify(name: str, size: int, limits: Limits) -> Optional[Tuple[Optional[int], int, Optional[int]]]:
    """``(kind, status, reason)`` for a file, or None if it isn't a photo, video or RAW
    (documents, sidecars and system files aren't logged)."""
    ext = os.path.splitext(name)[1].lower()
    if ext in PHOTO_EXTENSIONS:
        kind, cap, on = KIND.photo, limits.photo, limits.photos
    elif ext in VIDEO_EXTENSIONS:
        kind, cap, on = KIND.video, limits.video, limits.videos
    elif ext in RAW_EXTENSIONS:
        return None, STATUS.SKIPPED, REASON.UNSUPPORTED
    else:
        return None
    if size == 0:
        return kind, STATUS.SKIPPED, REASON.EMPTY
    if not on:
        return kind, STATUS.SKIPPED, REASON.TYPE_OFF
    if size > cap:
        return kind, STATUS.SKIPPED, REASON.TOO_LARGE
    return kind, STATUS.PENDING, None


def apply_size_limits(database: Database, limits: Limits, now: int) -> int:
    """After the size or type settings change: waiting files of a type that is turned off, or over a
    size limit, move to Skipped; skipped files that are allowed again go back to waiting. Files already
    being uploaded carry on. Returns how many changed."""
    n = 0
    with database.transaction() as con:
        for kind, on in ((KIND.photo, limits.photos), (KIND.video, limits.videos)):
            if on:
                n += con.execute(
                    "UPDATE files SET status = ?, reason = NULL, status_t = ? WHERE status = ? AND reason = ? "
                    "AND kind = ?", (STATUS.PENDING, now, STATUS.SKIPPED, REASON.TYPE_OFF, kind)).rowcount
            else:
                n += con.execute(
                    "UPDATE files SET status = ?, reason = ?, status_t = ? WHERE status IN (?, ?) AND kind = ?",
                    (STATUS.SKIPPED, REASON.TYPE_OFF, now, STATUS.PENDING, STATUS.QUEUED, kind)).rowcount
        n += con.execute(
            "UPDATE files SET status = ?, reason = ?, status_t = ? WHERE status IN (?, ?) AND "
            "((kind = ? AND size > ?) OR (kind = ? AND size > ?))",
            (STATUS.SKIPPED, REASON.TOO_LARGE, now, STATUS.PENDING, STATUS.QUEUED,
             KIND.photo, limits.photo, KIND.video, limits.video)).rowcount
        n += con.execute(
            "UPDATE files SET status = ?, reason = NULL, status_t = ? WHERE status = ? AND reason = ? AND "
            "((kind = ? AND size <= ? AND ?) OR (kind = ? AND size <= ? AND ?))",
            (STATUS.PENDING, now, STATUS.SKIPPED, REASON.TOO_LARGE,
             KIND.photo, limits.photo, int(limits.photos), KIND.video, limits.video, int(limits.videos))).rowcount
    return n


# --------------------------------------------------------------------------- folders


def _norm(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


def _inside(inner: str, outer: str) -> bool:
    return inner == outer or inner.startswith(outer.rstrip("\\/") + os.sep)


def add_folder(database: Database, path: str, mode: int, now: int, tags: Optional[Sequence[str]] = None) -> int:
    """Add a watched or upload-once folder. Nested folders (one inside another, of either
    kind) and repeats are refused. Returns the folder ID; the first scan is the caller's.
    ``tags`` (upload once only) go on every new upload from the folder (decision #112)."""
    if mode not in (MODE.WATCHED, MODE.ONCE):
        raise FolderError("Unknown folder kind.")
    tags = list(tags or [])
    if tags and mode != MODE.ONCE:
        raise FolderError("Tags are for Upload once folders.")
    if not config.valid_tags(tags):
        raise FolderError(TAGS_RULE)
    shown = os.path.abspath(path)
    if not config.storable_path(shown):
        readable = shown.encode("utf-8", "backslashreplace").decode("utf-8")
        raise FolderError(f"{readable} has a name that isn't valid UTF-8 text. Rename it, then add it.")
    if not os.path.isdir(shown):
        raise FolderError(f"{shown} isn't a folder this computer can reach.")
    new = _norm(shown)
    for own in (config.CODE_DIR, database.folder):
        if config.is_within(Path(shown), own):
            raise FolderError(f"{shown} is inside FlickrSync's own code or data folder, so it can't be added.")
    for (other,) in database.con.execute("SELECT path FROM folders WHERE mode != ?", (MODE.REQUESTED,)):
        old = _norm(other)
        if old == new:
            raise FolderError(f"{shown} is already added.")
        if _inside(new, old) or _inside(old, new):
            raise FolderError(f"{shown} and {other} are nested; one folder can't be inside another.")
    info = volumes.volume_for_path(shown)
    with database.transaction() as con:
        for hid, hpath in con.execute("SELECT id, path FROM folders WHERE mode = ?", (MODE.REQUESTED,)).fetchall():
            if _norm(hpath) == new:  # the drive's root, where files other apps asked for are kept: it becomes this folder
                con.execute("UPDATE folders SET path = ?, vol = ?, mode = ?, added_t = ?, scan_t = NULL, tags = ?, tags_t = ? "
                            "WHERE id = ?", (shown, (info.id or None) if info else None, mode, now,
                                             json.dumps(tags, ensure_ascii=False) if tags else None, now if tags else None, hid))
                return int(hid)  # its files stay; the first scan keeps every row whose size and time still match
        cur = con.execute("INSERT INTO folders (path, vol, mode, added_t, tags, tags_t) VALUES (?,?,?,?,?,?)",
                          (shown, (info.id or None) if info else None, mode, now,
                           json.dumps(tags, ensure_ascii=False) if tags else None, now if tags else None))
        return int(cur.lastrowid)


TAGS_RULE = ("Tags: at most 20, each 1 to 64 characters, no quotation marks, and none starting with "
             "\"flickrsync:\" (FlickrSync adds its own hidden tags).")


def folder_tags(raw: Optional[str]) -> List[str]:
    """The tags stored in a ``folders.tags`` or ``tags_news`` text (bad text reads as none)."""
    try:
        got = json.loads(raw) if raw else []
    except ValueError:
        return []
    return got if config.valid_tags(got) else []


def set_folder_tags(database: Database, folder_id: int, tags: Sequence[str], now: int) -> bool:
    """The user changed an upload-once folder's tags here. Returns True if they differ from before. The marks that
    showed another computer's change are cleared. The change is stamped after the tags it replaces, even when this
    computer's clock is behind the one that wrote them, so the newest edit always wins (a clock that runs fast on one
    computer can't pin its tags for ever)."""
    tags = list(tags)
    if not config.valid_tags(tags):
        raise FolderError(TAGS_RULE)
    row = database.con.execute("SELECT mode, tags, tags_t FROM folders WHERE id = ?", (folder_id,)).fetchone()
    if row is None:
        raise FolderError("That folder isn't on the list any more.")
    if row[0] != MODE.ONCE:
        raise FolderError("Tags are for Upload once folders.")
    if folder_tags(row[1]) == tags:
        database.con.execute("UPDATE folders SET tags_news = NULL WHERE id = ?", (folder_id,))
        return False
    database.con.execute("UPDATE folders SET tags = ?, tags_t = ?, tags_news = NULL WHERE id = ?",
                         (json.dumps(tags, ensure_ascii=False) if tags else None, max(now, (row[2] or 0) + 1), folder_id))
    return True


def apply_remote_tags(database: Database, folder_id: int, tags: Sequence[str], tags_t: int, by: str, now: int) -> bool:
    """Another computer changed this folder's tags later than we did: take them, and remember what the user last saw so
    the page can mark what was added and removed. ``tags_t`` is kept as it was written there, so computers don't pass
    a change back and forth."""
    tags = list(tags)
    if not config.valid_tags(tags):
        return False
    row = database.con.execute("SELECT mode, tags, tags_news FROM folders WHERE id = ?", (folder_id,)).fetchone()
    if row is None or row[0] != MODE.ONCE:
        return False
    mine = folder_tags(row[1])
    news = read_news(row[2])
    seen = news["seen"] if news else mine  # the baseline stays put while several changes arrive
    marks = None if sorted(tags) == sorted(seen) else json.dumps({"seen": seen, "by": str(by)[:64], "t": int(now)},
                                                                  ensure_ascii=False)
    database.con.execute("UPDATE folders SET tags = ?, tags_t = ?, tags_news = ? WHERE id = ?",
                         (json.dumps(tags, ensure_ascii=False) if tags else None, int(tags_t), marks, folder_id))
    return True


def read_news(raw: Optional[str]) -> Optional[dict]:
    try:
        got = json.loads(raw) if raw else None
    except ValueError:
        return None
    if isinstance(got, dict) and config.valid_tags(got.get("seen")) and isinstance(got.get("t"), int):
        return got
    return None


def dismiss_tags_news(database: Database, folder_id: int) -> None:
    """The user pressed Got it."""
    database.con.execute("UPDATE folders SET tags_news = NULL WHERE id = ?", (folder_id,))


def expire_tags_news(database: Database, now: int) -> int:
    """Clear marks older than seven days. Returns how many."""
    n = 0
    for fid, raw in database.con.execute("SELECT id, tags_news FROM folders WHERE tags_news IS NOT NULL").fetchall():
        news = read_news(raw)
        if news is None or now - news["t"] >= TAGS_NEWS_DAYS * 86400:
            database.con.execute("UPDATE folders SET tags_news = NULL WHERE id = ?", (fid,))
            n += 1
    return n


def set_folder_mode(database: Database, folder_id: int, mode: int) -> None:
    """Switch a folder between watched and upload once."""
    database.con.execute("UPDATE folders SET mode = ? WHERE id = ?", (mode, folder_id))


def remove_folder(database: Database, folder_id: int, now: int) -> None:
    """Stop looking at a folder. Nothing on disk or Flickr changes; skip entries of its files
    are kept in the archive."""
    with database.transaction() as con:
        _retire(con, "f.dir_id IN (SELECT id FROM dirs WHERE folder_id = ?)", (folder_id,), now)
        con.execute("DELETE FROM dirs WHERE folder_id = ?", (folder_id,))
        con.execute("DELETE FROM folders WHERE id = ?", (folder_id,))


def free_copies(con: sqlite3.Connection, where: str, args: Sequence, now: int) -> None:
    """The files matching ``where`` (alias ``f``) are about to go, or to be read afresh. A file skipped as a
    copy of one of them would otherwise stay skipped although its content never reached Flickr (decision #279).

    A copy of a file that was still to be sent is checked again from the beginning. If the file was sent and Flickr
    never answered, its content may be there: the copy becomes the same kind of Problem, for the user to
    decide (safety rule 8). A copy of a file whose content is on Flickr stays skipped, and its link to that file
    is removed, so that a later change to the file can't release it. A copy without a link therefore counts as
    on Flickr itself."""
    there = (f"(f.status = {STATUS.UPLOADED} OR (f.status = {STATUS.SKIPPED} AND f.reason IN "
             f"({REASON.ON_FLICKR}, {REASON.BY_OTHER}, {REASON.DELETED}, {REASON.MARKED_SAME})) "
             f"OR (f.status = {STATUS.SKIPPED} AND f.reason = {REASON.LOCAL_COPY} AND f.dup_id IS NULL))")
    on_flickr = f"SELECT f.id FROM files f WHERE ({where}) AND {there}"
    if con.execute(on_flickr + " LIMIT 1", args).fetchone() is not None:
        con.execute(f"UPDATE files SET dup_id = NULL WHERE status = {STATUS.SKIPPED} AND reason = {REASON.LOCAL_COPY} "
                    f"AND dup_id IN ({on_flickr})", args)
    for of, status, reason in (
            (f"(f.status = {STATUS.UPLOADING} OR (f.status = {STATUS.PROBLEM} AND f.reason = {REASON.INTERRUPTED}))",
             STATUS.PROBLEM, REASON.INTERRUPTED),
            (f"(f.status IN ({STATUS.PENDING}, {STATUS.QUEUED}, {STATUS.CLAIMED}, {STATUS.REVIEW}) "
             f"OR (f.status = {STATUS.PROBLEM} AND f.reason IS NOT {REASON.INTERRUPTED}) "
             f"OR (f.status = {STATUS.SKIPPED} AND f.reason = {REASON.LOCAL_COPY} AND f.dup_id IS NOT NULL))",
             STATUS.PENDING, None)):
        originals = f"SELECT f.id FROM files f WHERE ({where}) AND {of}"
        if con.execute(originals + " LIMIT 1", args).fetchone() is None:
            continue
        # literals, so the files_skipped index is used: only local copies are looked through
        copies = f"status = {STATUS.SKIPPED} AND reason = {REASON.LOCAL_COPY} AND dup_id IN ({originals})"
        if status == STATUS.PROBLEM:
            con.execute(
                "INSERT INTO events (t, level, code, file_id, detail) SELECT ?, ?, ?, c.id, "
                "substr(CASE WHEN d.path = '' THEN c.name ELSE d.path || '/' || c.name END || ?, 1, 200) "
                f"FROM files c JOIN dirs d ON d.id = c.dir_id WHERE c.id IN (SELECT id FROM files WHERE {copies})",
                (now, LEVEL.ERROR, EVENT.UPLOAD_PROBLEM, COPY_OF_INTERRUPTED, *args))
        con.execute(f"UPDATE files SET status = ?, status_t = ?, reason = ?, dup_id = NULL WHERE {copies}",
                    (status, now, reason, *args))


COPY_OF_INTERRUPTED = ": an identical file was sent and Flickr never confirmed it, and that file has changed or gone"


def _retire(con: sqlite3.Connection, where: str, args: Sequence, now: int) -> int:
    """Remove file rows matching ``where`` (alias ``f``). Skipped ones go to ``skip_archive``
    first, so the skip log stays permanent. Returns the number removed."""
    con.execute(
        "INSERT INTO skip_archive (folder_id, path, size, reason, how, flickr_id, peer, t) "
        "SELECT d.folder_id, CASE WHEN d.path = '' THEN f.name ELSE d.path || '/' || f.name END, "
        "f.size, f.reason, f.how, f.flickr_id, f.peer, ? "
        f"FROM files f JOIN dirs d ON d.id = f.dir_id WHERE f.status = ? AND f.reason IS NOT NULL AND ({where})",
        (now, STATUS.SKIPPED, *args))
    free_copies(con, where, args, now)  # after the archive: a copy that goes too keeps its entry
    ids = f"SELECT f.id FROM files f WHERE {where}"
    con.execute(f"DELETE FROM review WHERE file_id IN ({ids})", args)
    return con.execute(f"DELETE FROM files WHERE id IN ({ids})", args).rowcount


#: Public name for other modules (a file another app deleted leaves the index the same way).
retire = _retire


# --------------------------------------------------------------------------- listing

_Entry = Tuple[str, int, int]  # name, size, mtime


def _is_reparse_point(entry: "os.DirEntry") -> bool:
    """True for Windows junctions and other reparse points (not reported as symlinks), so
    folder links aren't followed there either. Always False off Windows."""
    attrs = getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
    return bool(attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _list_dir(path: str) -> Tuple[List[str], List[_Entry], set, int]:
    """``(subfolders, media files, names that couldn't be read, errors)`` of one directory.
    Raises OSError if the directory itself can't be listed."""
    subdirs: List[str] = []
    files: List[_Entry] = []
    unreadable: set = set()
    errors = 0
    with os.scandir(path) as it:
        for entry in it:
            name = entry.name
            try:
                if entry.is_dir(follow_symlinks=False):
                    low = name.lower()
                    if not name.startswith(".") and low not in SKIP_DIRS and not _is_reparse_point(entry):
                        subdirs.append(name)
                    continue
                if name.startswith((".", "~$")):
                    continue
                ext = os.path.splitext(name)[1].lower()
                if ext not in PHOTO_EXTENSIONS and ext not in VIDEO_EXTENSIONS and ext not in RAW_EXTENSIONS:
                    continue
                if not entry.is_file():
                    continue
                st = entry.stat()
                files.append((name, st.st_size, int(st.st_mtime)))
            except OSError:
                unreadable.add(name)
                errors += 1
    return subdirs, files, unreadable, errors


def _join(rel: str, name: str) -> str:
    return f"{rel}/{name}" if rel else name


def _abs(root: str, rel: str) -> str:
    return os.path.join(root, *rel.split("/")) if rel else root


# --------------------------------------------------------------------------- the scan


class _Scan:
    def __init__(self, database: Database, folder_id: int, root: str, full: bool, now: int, limits: Limits,
                 should_stop: Optional[Callable[[], bool]]):
        self.db = database
        self.con = database.con
        self.folder_id = folder_id
        self.root = root
        self.full = full
        self.now = now
        self.limits = limits
        self.should_stop = should_stop
        self.result = ScanResult(full=full)

    # -- helpers

    def root_answers(self) -> bool:
        try:
            return os.path.isdir(self.root) and os.stat(self.root) is not None
        except OSError:
            return False

    def had_files(self) -> bool:
        return self.con.execute(
            "SELECT 1 FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.folder_id = ? LIMIT 1",
            (self.folder_id,)).fetchone() is not None

    def dir_row(self, rel: str) -> Optional[Tuple[int, Optional[int]]]:
        return self.con.execute("SELECT id, mtime FROM dirs WHERE folder_id = ? AND path = ?",
                                (self.folder_id, rel)).fetchone()

    def stopping(self) -> bool:
        return bool(self.should_stop and self.should_stop())

    # -- one directory

    def list_one(self, rel: str) -> Optional[List[str]]:
        """List one directory and bring its rows up to date. Returns the subfolders found
        (None if the directory couldn't be read, or the whole folder looks unplugged)."""
        path = _abs(self.root, rel)
        try:
            before = int(os.stat(path).st_mtime)
            subdirs, files, unreadable, errors = _list_dir(path)
        except OSError:
            self.result.errors += 1
            return None
        self.result.errors += errors
        if rel == "" and not subdirs and not files and not unreadable and self.had_files():
            self.result.status = "offline"  # populated before, empty now: assume unplugged
            return None
        self.result.dirs_listed += 1
        recent = False
        with self.db.transaction() as con:
            row = self.dir_row(rel)
            if row is None:
                dir_id = int(con.execute("INSERT INTO dirs (folder_id, path) VALUES (?, ?)",
                                         (self.folder_id, rel)).lastrowid)
            else:
                dir_id = row[0]
            existing: Dict[str, Tuple[int, int, int, int]] = {
                name: (fid, size, mtime, status) for fid, name, size, mtime, status in con.execute(
                    "SELECT id, name, size, mtime, status FROM files WHERE dir_id = ?", (dir_id,))}
            found = set()
            for name, size, mtime in files:
                found.add(name)
                if self.now - mtime < RECENT_SECONDS:
                    recent = True
                    self.result.waiting += 1
                    continue
                old = existing.get(name)
                cls = classify(name, size, self.limits)
                if cls is None:
                    continue
                kind, status, reason = cls
                if old is None:
                    con.execute(
                        "INSERT INTO files (dir_id, name, size, mtime, kind, status, status_t, reason) "
                        "VALUES (?,?,?,?,?,?,?,?)", (dir_id, name, size, mtime, kind, status, self.now, reason))
                    self.result.new += 1
                elif (old[1], old[2]) != (size, mtime) and old[3] != STATUS.UPLOADING:
                    free_copies(con, "f.id = ?", (old[0],), self.now)
                    con.execute(
                        "UPDATE files SET size=?, mtime=?, kind=?, fmt=NULL, taken=NULL, width=NULL, height=NULL, "
                        "sha1=NULL, status=?, status_t=?, reason=?, how=NULL, flickr_id=NULL, peer=NULL, "
                        "dup_id=NULL WHERE id=?", (size, mtime, kind, status, self.now, reason, old[0]))
                    con.execute("DELETE FROM review WHERE file_id = ?", (old[0],))
                    self.result.changed += 1
            gone = [v[0] for n, v in existing.items() if n not in found and n not in unreadable]
            for i in range(0, len(gone), _CHUNK):
                part = gone[i:i + _CHUNK]
                marks = ",".join("?" * len(part))
                self.result.removed += _retire(con, f"f.id IN ({marks})", part, self.now)
            # A too-recent file keeps this folder's time unset, so the next quick rescan lists it again.
            con.execute("UPDATE dirs SET mtime = ? WHERE id = ?", (None if recent else before, dir_id))
            con.execute("INSERT OR IGNORE INTO scan_seen (dir_id) VALUES (?)", (dir_id,))
        return subdirs

    def drop_dir(self, dir_id: int) -> None:
        with self.db.transaction() as con:
            self.result.removed += _retire(con, "f.dir_id = ?", (dir_id,), self.now)
            con.execute("DELETE FROM dirs WHERE id = ?", (dir_id,))

    # -- walks

    def new_tree(self, stack: Deque[str]) -> None:
        """List directories from ``stack`` and everything below them."""
        while stack:
            if self.stopping():
                self.result.status = "stopped"
                return
            rel = stack.pop()
            subdirs = self.list_one(rel)
            if self.result.status == "offline":
                return
            if subdirs is None:
                row = self.dir_row(rel)  # unreadable: keep what we know
                if row:
                    self.con.execute("INSERT OR IGNORE INTO scan_seen (dir_id) VALUES (?)", (row[0],))
                    self.keep_below(rel)  # its subfolders stay as they were
                continue
            for name in subdirs:
                stack.append(_join(rel, name))

    def keep_below(self, rel: str) -> None:
        """Mark known subfolders of an unreadable folder as seen, so a full scan keeps them."""
        prefix = f"{rel}/" if rel else ""
        self.con.execute(
            "INSERT OR IGNORE INTO scan_seen (dir_id) SELECT id FROM dirs WHERE folder_id = ? AND "
            "path != '' AND substr(path, 1, ?) = ?", (self.folder_id, len(prefix), prefix))

    def full_scan(self) -> None:
        self.new_tree(deque([""]))
        if self.result.status != "ok":
            return
        with self.db.transaction() as con:
            for (dir_id,) in con.execute(
                    "SELECT id FROM dirs WHERE folder_id = ? AND id NOT IN (SELECT dir_id FROM scan_seen)",
                    (self.folder_id,)).fetchall():
                self.result.removed += _retire(con, "f.dir_id = ?", (dir_id,), self.now)
                con.execute("DELETE FROM dirs WHERE id = ?", (dir_id,))

    def quick_scan(self) -> None:
        last_id = int(self.con.execute("SELECT coalesce(max(id), 0) FROM dirs WHERE folder_id = ?",
                                       (self.folder_id,)).fetchone()[0])
        after = 0
        while True:
            page = self.con.execute(
                "SELECT id, path, mtime FROM dirs WHERE folder_id = ? AND id > ? AND id <= ? ORDER BY id LIMIT ?",
                (self.folder_id, after, last_id, _CHUNK)).fetchall()
            if not page:
                return
            after = page[-1][0]
            for dir_id, rel, stored in page:
                if self.stopping():
                    self.result.status = "stopped"
                    return
                try:
                    st = os.stat(_abs(self.root, rel))
                except (FileNotFoundError, NotADirectoryError):
                    st = None
                except OSError:  # can't be read right now: keep what we know
                    self.result.errors += 1
                    continue
                if st is None or not stat.S_ISDIR(st.st_mode):
                    if not self.root_answers():
                        self.result.status = "offline"  # the drive went away, not the folder
                        return
                    self.drop_dir(dir_id)
                    continue
                if stored is not None and int(st.st_mtime) == stored:
                    continue
                subdirs = self.list_one(rel)
                if self.result.status == "offline":
                    return
                if subdirs is None:
                    continue
                fresh = deque(_join(rel, n) for n in subdirs if self.dir_row(_join(rel, n)) is None)
                self.new_tree(fresh)
                if self.result.status != "ok":
                    return


def scan_folder(database: Database, folder_id: int, *, full: bool = False, now: int, limits: Limits = Limits(),
                rescan: bool = False, fat: Optional[bool] = None,
                should_stop: Optional[Callable[[], bool]] = None) -> ScanResult:
    """Scan one folder. ``full`` lists every subfolder; otherwise only changed ones (FAT drives
    and a folder never scanned before get a full scan anyway). ``rescan`` marks an upload-once
    "Rescan for new files". ``should_stop`` is checked between subfolders."""
    con = database.con
    row = con.execute("SELECT path, scan_t FROM folders WHERE id = ?", (folder_id,)).fetchone()
    if row is None:
        raise KeyError(folder_id)
    root, scan_t = row
    if fat is None:
        info = volumes.volume_for_path(root)
        fat = bool(info and volumes.is_fat(info.fs))
    known = con.execute("SELECT 1 FROM dirs WHERE folder_id = ? LIMIT 1", (folder_id,)).fetchone() is not None
    do_full = full or fat or not known or scan_t is None
    scan = _Scan(database, folder_id, root, do_full, now, limits, should_stop)
    if not scan.root_answers():
        scan.result.status = "offline"
        return scan.result
    con.execute("CREATE TEMP TABLE IF NOT EXISTS scan_seen (dir_id INTEGER PRIMARY KEY)")
    con.execute("DELETE FROM scan_seen")
    try:
        scan.full_scan() if do_full else scan.quick_scan()
    finally:
        con.execute("DELETE FROM scan_seen")
    result = scan.result
    if result.status == "ok":
        if rescan:
            con.execute("UPDATE folders SET scan_t = ?, rescan_t = ?, rescan_new = ? WHERE id = ?",
                        (now, now, result.new, folder_id))
        else:
            con.execute("UPDATE folders SET scan_t = ? WHERE id = ?", (now, folder_id))
    return result
