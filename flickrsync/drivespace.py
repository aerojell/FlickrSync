"""Google Drive space: how full the account is and how much of it is FlickrSync's, and the four levels that decide
whether the weekly Drive backup copy and a new-computer package may be written
(PLAN.md -> *Backups and recovery* -> *Google Drive space*, decision #81).

Measured without any Google API or login: the free and total space the operating system reports for the Google Drive
volume (``shutil.disk_usage`` on the Drive path), and the sum of file sizes in FlickrSync's own folders (directory
listings only, so an online-only file is never downloaded). Checked every 6 hours, after each Drive backup copy,
when a write to Drive fails, and on *Check now*. Nothing is ever deleted here to make room.

What is kept (``drive-space.json`` in the data folder, under 2 KB): when the last check was, when a write was last
refused, and one total per day for the last 30 days (for the weekly growth). Standard library only.
"""
from __future__ import annotations

import errno
import os
import shutil
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from cedarwoodcommon import files
from flickrsync import log as _log

log = _log.get("drivespace")

STATE_FILE = "drive-space.json"
SUBFOLDERS = ("backups", "shared", "export", "drive-index")
CHECK_EVERY_S = 6 * 3600
HISTORY_DAYS = 30

GB = 1 << 30
MB = 1 << 20
LOW_BYTES, LOW_FRACTION = 5 * GB, 0.10
ALMOST_BYTES = 1 * GB
MARGIN_BYTES = 500 * MB  #: left over after the next Drive copy

OK, LOW, ALMOST, FULL = "ok", "low", "almost_full", "full"

_NO_SPACE_ERRNO = {errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC)}
_NO_SPACE_WINERROR = {39, 112}  #: ERROR_HANDLE_DISK_FULL, ERROR_DISK_FULL


def is_space_error(exc: BaseException) -> bool:
    """Did a write fail because Google Drive (or the disk under it) has no room?"""
    if not isinstance(exc, OSError):
        return False
    return exc.errno in _NO_SPACE_ERRNO or getattr(exc, "winerror", None) in _NO_SPACE_WINERROR


def level_for(total: Optional[int], free: Optional[int], need_next: int = 0, refused: bool = False) -> str:
    """The level for these numbers. Unknown space counts as OK (only a refused write can say otherwise)."""
    if refused:
        return FULL
    if total is None or free is None:
        return OK
    if free < ALMOST_BYTES or (need_next and free < need_next + MARGIN_BYTES):
        return ALMOST
    if free < LOW_BYTES or free < LOW_FRACTION * total:
        return LOW
    return OK


def folder_size(path: Path, mine: Optional[str] = None) -> Tuple[int, int]:
    """``(bytes of everything, bytes of files that belong to ``mine``)`` under ``path``: file sizes only, from the
    listing. A file belongs to a computer when its name or a folder above it (inside ``path``) starts with the ID."""
    total = own = 0
    stack: List[Tuple[str, bool]] = [(str(path), False)]
    while stack:
        top, top_mine = stack.pop()
        try:
            with os.scandir(top) as it:
                for e in it:
                    is_mine = top_mine or (mine is not None and e.name.startswith(mine))
                    try:
                        if e.is_dir(follow_symlinks=False):
                            stack.append((e.path, is_mine))
                        elif e.is_file(follow_symlinks=False):
                            n = e.stat(follow_symlinks=False).st_size
                            total += n
                            if is_mine:
                                own += n
                    except OSError:
                        continue
        except OSError:
            continue
    return total, own


class DriveSpace:
    """Measures Google Drive space and keeps the level. ``drive_folder`` is the ``FlickrSync`` folder in Drive (or
    ``None`` when Google Drive isn't set up)."""

    def __init__(self, data_dir: Path, drive_folder: Optional[Path], computer_id: str, *,
                 clock: Callable[[], float] = time.time,
                 usage: Callable[[Path], Any] = shutil.disk_usage):
        self.path = Path(data_dir) / STATE_FILE
        self.drive = Path(drive_folder) if drive_folder is not None else None
        self.me = computer_id
        self._clock = clock
        self._usage = usage

    # ---- state

    def _load(self) -> dict:
        obj, status = files.read_json(self.path)
        if obj is None:
            return {"v": 1, "checked": None, "refused": None, "history": [], "last": None}
        obj.setdefault("history", [])
        return obj

    def _save(self, st: dict) -> None:
        files.atomic_write_json(self.path, st)

    # ---- measuring

    def due(self, now: int) -> bool:
        t = self._load().get("checked")
        return not isinstance(t, int) or now - t >= CHECK_EVERY_S or now < t - 3600

    def check(self, now: int, need_next: int = 0) -> dict:
        """Measure now and keep the result. ``need_next`` is the size of the next Drive copy (0 if unknown)."""
        st = self._load()
        total = used = free = None
        if self.drive is not None:
            try:
                u = self._usage(self.drive if self.drive.exists() else self.drive.parent)
                total, used, free = int(u.total), int(u.used), int(u.free)
            except (OSError, ValueError, AttributeError):
                log.info("the free space on the Google Drive volume can't be read")
        by_folder: Dict[str, int] = {}
        mine = 0
        if self.drive is not None:
            for name in SUBFOLDERS:
                size, own = folder_size(self.drive / name, self.me)
                by_folder[name] = size
                mine += own
        flickrsync = sum(by_folder.values())
        refused = st.get("refused")
        if isinstance(refused, int) and free is not None and free >= ALMOST_BYTES:
            refused = None  # space was freed
        hist = [h for h in st["history"] if isinstance(h, list) and len(h) == 2 and now - h[0] < HISTORY_DAYS * 86400]
        if not hist or now - hist[-1][0] >= 86400 or now < hist[-1][0]:
            hist.append([int(now), flickrsync])
        st.update(checked=int(now), refused=refused, history=hist[-HISTORY_DAYS:],
                  last={"total": total, "used": used, "free": free, "by_folder": by_folder, "mine": mine,
                        "flickrsync": flickrsync, "need_next": int(need_next)})
        self._save(st)
        return self.card(now)

    def card(self, now: int) -> dict:
        """What the Backups tab's card shows, from the last check (nothing is measured here)."""
        st = self._load()
        last = st.get("last") or {}
        total, used, free = last.get("total"), last.get("used"), last.get("free")
        refused = isinstance(st.get("refused"), int)
        level = level_for(total, free, int(last.get("need_next") or 0), refused)
        mine_fs = int(last.get("flickrsync") or 0)
        other = None if used is None else max(0, used - mine_fs)
        hist = st.get("history") or []
        growth = None
        if len(hist) >= 2 and hist[-1][0] - hist[0][0] >= 86400:
            growth = int((hist[-1][1] - hist[0][1]) * 7 * 86400 / (hist[-1][0] - hist[0][0]))
        note = None
        if total is not None and free is not None and used is not None and mine_fs < 0.5 * used:
            note = "Most of your Google storage isn't FlickrSync's; it is shared with Gmail and Google Photos."
        return {"checked": st.get("checked"), "level": level, "known": total is not None,
                "account": {"total": total, "used": used, "free": free, "other": other},
                "flickrsync": {"total": mine_fs, "by_folder": last.get("by_folder") or {}, "mine": last.get("mine", 0)},
                "weekly_growth": growth, "refused_t": st.get("refused") if refused else None,
                "note": note, "counts_files_only": True}

    # ---- the levels' effects

    def level(self, now: int) -> str:
        return self.card(now)["level"]

    def blocks_drive_copy(self, now: int) -> Optional[str]:
        """The reason the weekly Drive copy must wait, or ``None``. Backups on this computer are never blocked."""
        lv = self.level(now)
        if lv == ALMOST:
            return "Google Drive is almost full"
        if lv == FULL:
            return "Google Drive has no room"
        return None

    def blocks_package(self, now: int) -> Optional[str]:
        """The same for creating a new-computer package."""
        return self.blocks_drive_copy(now)

    def blocks_uploads(self, now: int) -> bool:
        """At *Full* Drive refuses the shared files, so uploads pause like an unreachable shared folder."""
        return self.level(now) == FULL

    # ---- write results

    def write_failed(self, now: int, exc: BaseException) -> bool:
        """Call when a write into the ``FlickrSync`` folder failed. Marks *Full* if it was for lack of room and
        measures again. Returns True if it was a space error."""
        full = is_space_error(exc)
        self.check(now)  # first, so that a refusal made now isn't cleared by this very check
        if full:
            st = self._load()
            st["refused"] = int(now)
            self._save(st)
        return full

    def write_ok(self, now: int) -> None:
        st = self._load()
        if st.get("refused") is not None:
            st["refused"] = None
            self._save(st)
