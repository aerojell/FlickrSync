"""App folders shared by all Cedarwood apps (spec sections 2, 5.1 and 11).

* ``app.json``: who an app is (:func:`write_app_json`, :func:`discover_apps`).
* ``status.json``: what it's busy with, and taking turns on removable drives
  (:class:`StatusPublisher`, :func:`read_status`, :class:`DriveTurns`).
* The per-computer exchange in ``CedarwoodApps-local/``: moves, local deletions
  and ``fingerprints.db`` (:func:`stream_files`, :func:`parse_moved`,
  :func:`parse_deleted_local`, :class:`FingerprintLookup`).

Other apps' files are read-only input: nothing here writes outside the
calling app's own folder. Nothing here knows about Flickr.
"""
from __future__ import annotations

import os
import re
import sqlite3
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import files

APP_NAME_RE = re.compile(r"^[A-Za-z0-9-]+$")
LOCAL_FOLDER = "CedarwoodApps-local"
DRIVE_FOLDER = "CedarwoodApps"

#: A status older than this counts as idle (the app may have crashed). Spec 11.8.
STATUS_FRESH_SECONDS = 120
#: Apps replace status.json at most this often. Spec 11.8.
STATUS_MIN_INTERVAL = 60
#: How long to wait for another app that's busy with a removable drive. Spec 11.8.
DRIVE_TURN_MAX_WAIT = 30 * 60


def valid_app_name(name: str) -> bool:
    return bool(APP_NAME_RE.match(name or ""))


def _home() -> Path:
    return Path(os.path.expanduser("~"))


def local_exchange_root(platform: Optional[str] = None, env: Optional[Dict[str, str]] = None) -> Path:
    """``<local data>/CedarwoodApps-local`` (spec 11.1).

    ``%LOCALAPPDATA%`` on Windows, ``~/Library/Application Support`` on macOS,
    ``~/.local/share`` on Linux. The spec fixes these paths so every app finds
    the same folder; XDG variables are deliberately not consulted.
    """
    platform = platform or sys.platform
    env = os.environ if env is None else env
    if platform == "win32":
        base = env.get("LOCALAPPDATA") or str(_home() / "AppData" / "Local")
        return Path(base) / LOCAL_FOLDER
    if platform == "darwin":
        return _home() / "Library" / "Application Support" / LOCAL_FOLDER
    return _home() / ".local" / "share" / LOCAL_FOLDER


# --------------------------------------------------------------------------- app.json


def write_app_json(
    folder: Path,
    app: str,
    version: str,
    now: int,
    *,
    writes: Optional[List[str]] = None,
    account_nsid: Optional[str] = None,
    local: bool = False,
    dashboard_url: Optional[str] = None,
    dashboard_item_url: Optional[str] = None,
) -> Path:
    """Write this app's ``app.json`` into its own ``folder`` (named after the app)."""
    if not valid_app_name(app):
        raise ValueError(f"app names are letters, digits and '-': {app!r}")
    folder = Path(folder)
    if folder.name != app:
        raise ValueError("an app writes app.json only in its own folder")
    if not local and not account_nsid:
        raise ValueError("app.json in Google Drive needs account_nsid")
    obj: Dict[str, Any] = {"v": 1, "app": app, "version": version}
    if writes is not None:
        obj["writes"] = list(writes)
    if account_nsid:
        obj["account_nsid"] = account_nsid
    obj["updated_t"] = int(now)
    if dashboard_url:
        obj["dashboard_url"] = dashboard_url
    if dashboard_item_url:
        obj["dashboard_item_url"] = dashboard_item_url
    if local:
        obj["scope"] = "local"
    path = folder / "app.json"
    files.atomic_write_json(path, obj)
    return path


@dataclass
class AppInfo:
    name: str
    folder: Path
    app_json: Optional[dict]
    status: str  #: files.JSON_* status of app.json, or "mismatch" if it names another app


def discover_apps(root: Path, exclude: Tuple[str, ...] = ()) -> List[AppInfo]:
    """Every app folder under ``root`` (``CedarwoodApps/`` or ``CedarwoodApps-local/``).

    Folders with invalid or ignored names are skipped. An ``app.json`` whose
    ``app`` differs from its folder name is reported as ``"mismatch"`` and its
    contents aren't used, so one app can't speak for another.
    """
    out: List[AppInfo] = []
    try:
        entries = sorted(os.scandir(root), key=lambda e: e.name)
    except (FileNotFoundError, NotADirectoryError):
        return out
    for e in entries:
        if not e.is_dir() or files.is_ignored_name(e.name) or not valid_app_name(e.name) or e.name in exclude:
            continue
        obj, status = files.read_json(Path(e.path) / "app.json")
        if obj is not None and obj.get("app") != e.name:
            obj, status = None, "mismatch"
        out.append(AppInfo(e.name, Path(e.path), obj, status))
    return out


# --------------------------------------------------------------------------- status.json and drive turns


class StatusPublisher:
    """Keeps this app's ``status.json`` current while writing as little as possible.

    Call :meth:`publish` regularly (e.g. every few seconds) with the current
    state. It writes when the state changed, at most once a minute (a change
    that arrives sooner is written on a later call), and while the app is busy
    it refreshes ``updated_t`` once a minute so others don't mistake it for a
    crashed app. When idle and unchanged it doesn't write at all.
    """

    def __init__(self, folder: Path, app: str, api_port: Optional[int] = None):
        if not valid_app_name(app) or Path(folder).name != app:
            raise ValueError("status.json goes in the app's own folder")
        self.path = Path(folder) / "status.json"
        self.app = app
        self.api_port = api_port
        self._last_state: Optional[tuple] = None
        self._last_write_t: Optional[int] = None

    def publish(self, now: int, busy_vols=(), heavy: bool = False, on_battery_pause: Optional[bool] = None) -> bool:
        state = (tuple(sorted(set(busy_vols))), bool(heavy), on_battery_pause)
        busy = bool(state[0]) or state[1]
        since = None if self._last_write_t is None else now - self._last_write_t
        if since is not None and since < STATUS_MIN_INTERVAL:
            return False
        if since is not None and state == self._last_state and not busy:
            return False
        obj: Dict[str, Any] = {"v": 1, "app": self.app, "updated_t": int(now), "busy_vols": list(state[0]), "heavy": state[1]}
        if on_battery_pause is not None:
            obj["on_battery_pause"] = on_battery_pause
        if self.api_port is not None:
            obj["api_port"] = self.api_port
        files.atomic_write_json(self.path, obj)
        self._last_state, self._last_write_t = state, int(now)
        return True


@dataclass
class AppStatus:
    app: str
    busy_vols: Tuple[str, ...]
    heavy: bool
    fresh: bool  #: updated in the last 2 minutes; a stale status counts as idle


def read_status(path: Path, now: int) -> Optional[AppStatus]:
    obj, status = files.read_json(path)
    if obj is None:
        return None
    t = obj.get("updated_t")
    vols = obj.get("busy_vols")
    if not isinstance(t, int) or isinstance(t, bool) or not isinstance(vols, list):
        return None
    vols_t = tuple(v for v in vols if isinstance(v, str) and v)
    fresh = -STATUS_FRESH_SECONDS < now - t < STATUS_FRESH_SECONDS
    return AppStatus(str(obj.get("app", "")), vols_t if fresh else (), bool(obj.get("heavy")) and fresh, fresh)


def apps_busy_with(local_root: Path, vol: str, now: int, own_app: str) -> List[str]:
    """Names of other apps on this computer whose fresh status says they're busy with ``vol``."""
    busy = []
    for info in discover_apps(local_root, exclude=(own_app,)):
        st = read_status(info.folder / "status.json", now)
        if st and vol in st.busy_vols:
            busy.append(info.name)
    return busy


class DriveTurns:
    """Taking turns on removable drives (spec 11.8).

    Before a full scan or hashing on a removable volume, ask :meth:`may_start`.
    While another app is busy with it, the answer is "wait", for at most 30
    minutes from the first time this app had to wait; after that it goes ahead
    anyway. Memory is bounded by the number of volumes being waited on.
    """

    def __init__(self, local_root: Path, own_app: str, max_wait: int = DRIVE_TURN_MAX_WAIT):
        self.local_root = Path(local_root)
        self.own_app = own_app
        self.max_wait = max_wait
        self._waiting_since: Dict[str, int] = {}

    def may_start(self, vol: str, now: int) -> Tuple[bool, List[str]]:
        """``(True, [])`` to go ahead, or ``(False, busy_apps)`` to wait and ask again later.
        Going ahead after the 30 minutes returns ``(True, busy_apps)``."""
        busy = apps_busy_with(self.local_root, vol, now, self.own_app)
        if not busy:
            self._waiting_since.pop(vol, None)
            return True, []
        first = self._waiting_since.setdefault(vol, now)
        if now - first >= self.max_wait:
            self._waiting_since.pop(vol, None)
            return True, busy
        return False, busy


# --------------------------------------------------------------------------- local exchange files


def stream_files(folder: Path, base: str, instances: bool = False) -> List[Path]:
    """Files of one stream in an app folder, oldest month first.

    Matches ``<base>[-<YYYY-MM>].jsonl[.gz]``, and with ``instances=True`` also
    ``<base>-<instance>[-<YYYY-MM>].jsonl[.gz]`` (spec 2). An instance is
    letters, digits and ``_``. Ignored names (conflict copies, temporary files)
    are skipped by :func:`files.list_files`.
    """
    inst = r"(?:-(?P<inst>[A-Za-z0-9_]+))?" if instances else ""
    rx = re.compile(r"^" + re.escape(base) + inst + r"(?:-(?P<month>\d{4}-\d{2}))?\.jsonl(?:\.gz)?$")
    picked = []
    for p in files.list_files(folder):
        m = rx.match(p.name)
        if m:
            picked.append(((m.groupdict().get("inst") or ""), m.group("month") or "9999-99", p))
    picked.sort(key=lambda x: (x[0], x[1]))
    return [p for _, _, p in picked]


def _str(rec: dict, key: str) -> Optional[str]:
    v = rec.get(key)
    return v if isinstance(v, str) and v else None


def _int(rec: dict, key: str) -> Optional[int]:
    v = rec.get(key)
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def _sha1(rec: dict) -> Optional[bytes]:
    v = rec.get("sha1")
    if not isinstance(v, str):
        return None
    try:
        return files.hex_to_sha1(v)
    except ValueError:
        return None


def _rel(path: Optional[str]) -> Optional[str]:
    """A path from the volume root: '/' separators, relative, no '..'."""
    if not path or "\\" in path or path.startswith("/") or any(p in ("", ".", "..") for p in path.split("/")):
        return None
    return path


@dataclass(frozen=True)
class Moved:
    t: int
    vol: str
    src: str
    to_vol: str
    dst: str
    size: int
    mtime: int
    sha1: Optional[bytes]


@dataclass(frozen=True)
class DeletedLocal:
    t: int
    vol: str
    path: str
    size: Optional[int]
    sha1: Optional[bytes]
    reason: Optional[str]


def parse_moved(rec: dict) -> Optional[Moved]:
    """A ``moved.jsonl`` line (11.3), or None if a required field is missing or wrong."""
    t, vol, size, mtime = _int(rec, "t"), _str(rec, "vol"), _int(rec, "size"), _int(rec, "mtime")
    src, dst = _rel(_str(rec, "from")), _rel(_str(rec, "to"))
    if None in (t, vol, size, mtime, src, dst):
        return None
    return Moved(t, vol, src, _str(rec, "to_vol") or vol, dst, size, mtime, _sha1(rec))


def parse_deleted_local(rec: dict) -> Optional[DeletedLocal]:
    """A ``deleted-local.jsonl`` line (11.4), or None if a required field is missing or wrong."""
    t, vol, path = _int(rec, "t"), _str(rec, "vol"), _rel(_str(rec, "path"))
    if None in (t, vol, path):
        return None
    return DeletedLocal(t, vol, path, _int(rec, "size"), _sha1(rec), _str(rec, "reason"))


class FingerprintLookup:
    """Read-only lookups in another app's ``fingerprints.db`` (spec 11.5).

    A fingerprint is returned only when the row's size and mtime match the
    file exactly; anything else (missing file, locked, newer format, damaged)
    just means "not known", and the caller hashes the file itself.
    """

    def __init__(self, path: Path):
        self.path = Path(path)
        self._con: Optional[sqlite3.Connection] = None
        self._usable: Optional[bool] = None
        self._lock = threading.RLock()  # the engine's threads share one lookup

    def _connect(self) -> Optional[sqlite3.Connection]:
        if self._usable is False:
            return None
        if self._con is None:
            if not self.path.is_file():
                return None  # it may appear later; try again next time
            con = None
            try:
                con = sqlite3.connect(f"{self.path.resolve().as_uri()}?mode=ro", uri=True, timeout=1.0,
                                      check_same_thread=False)
                version = con.execute("PRAGMA user_version").fetchone()[0]
            except sqlite3.Error:
                if con is not None:
                    con.close()  # never leave another app's file open (it would stay locked on Windows)
                return None
            if version != 1:
                con.close()
                self._usable = False
                return None
            self._con = con
        return self._con

    def lookup(self, vol: str, path: str, size: int, mtime: int) -> Optional[bytes]:
        with self._lock:
            con = self._connect()
            if con is None:
                return None
            try:
                row = con.execute("SELECT size, mtime, sha1 FROM files WHERE vol = ? AND path = ?",
                                  (vol, path)).fetchone()
            except sqlite3.Error:
                self.close()
                return None
        if row and row[0] == size and row[1] == mtime and isinstance(row[2], bytes) and len(row[2]) == 20:
            return row[2]
        return None

    def close(self) -> None:
        with self._lock:
            if self._con is not None:
                self._con.close()
                self._con = None

    def __enter__(self) -> "FingerprintLookup":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
