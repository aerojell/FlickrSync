"""The weekly backup copy in Google Drive, and reading it back (PLAN.md -> *Backups and recovery*, decision #81).

Once a week (about 3 AM on Sunday, or the next time the computer is on) the newest local backup is rewritten
without ``catalog.db`` (the shared snapshot covers it) and without ``login.json`` (the Flickr token never goes to
Google Drive; the user reconnects in Setup), checked, and written into ``FlickrSync/backups/<computer-id>/`` as
``flickrsync-drive-<computer>-<YYYYMMDD-HHMM>.zip``. The 4 newest of this computer's own copies are kept. The copy
is skipped when nothing changed since the previous one, waits on battery like the local backup, and waits while
Google Drive is almost full (:mod:`flickrsync.drivespace`). Other computers never download it.

This module writes only into ``backups/<this computer>/`` in Drive, and only files named like its own copies.
Reading a copy (``copies``, ``fetch``) never writes to Drive. Standard library only.
"""
from __future__ import annotations

import contextlib
import os
import re
import secrets
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, List, Optional, Tuple

from cedarwoodcommon import files
from flickrcommon import exchange
from flickrsync import backup as B
from flickrsync import log as _log
from flickrsync.drivespace import DriveSpace

log = _log.get("drivebackup")

DRIVE_BACKUPS = "backups"
NAME_RE = re.compile(r"^flickrsync-drive-([A-Za-z0-9_-]+)-(\d{8}-\d{4})\.zip$")
KEEP = 4
EVERY_S = 7 * 86400
SLOT_HOUR = 3
RETRY_AFTER_FAIL_S = 3600
DROP = (B.CATALOG_DB, B.LOGIN)  #: never in the Drive copy
TAKEOVER_SILENT_S = 24 * 3600
EXTRA_KEY = "drive"  #: this service's entry in the local ``manifest.json``
_DAY = 86400


@dataclass
class DriveCopy:
    name: str
    path: Path
    computer: str
    t: int
    size: int


def slot(now: int, utc_offset: int = 0) -> int:
    """The latest Sunday 03:00 (local time) at or before ``now``, in UTC seconds."""
    local = int(now) + int(utc_offset)
    day = local // _DAY
    weekday = (day + 3) % 7  # Monday = 0 (1 Jan 1970 was a Thursday)
    sunday = day - (weekday + 1) % 7
    t = sunday * _DAY + SLOT_HOUR * 3600 - int(utc_offset)
    return t - 7 * _DAY if t > now else t


# ---------------------------------------------------------------------------------------- looking at the copies

def _list(folder: Path, computer: str) -> List[DriveCopy]:
    out: List[DriveCopy] = []
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return out
    for e in entries:
        m = NAME_RE.match(e.name)
        if not m or m.group(1) != computer:
            continue
        try:
            if e.is_file(follow_symlinks=False):
                out.append(DriveCopy(e.name, Path(e.path), computer, B._stamp_to_t(m.group(2)),
                                     e.stat(follow_symlinks=False).st_size))
        except (OSError, ValueError):
            continue
    out.sort(key=lambda c: (c.t, c.name), reverse=True)
    return out


def copies(drive_folder: Path, computer: str) -> List[DriveCopy]:
    """One computer's copies in ``FlickrSync/backups/<computer>/``, newest first. Names and sizes only: an
    online-only file isn't downloaded."""
    return _list(Path(drive_folder) / DRIVE_BACKUPS / computer, computer)


def computers(drive_folder: Path) -> List[Tuple[str, int, int]]:
    """``(computer ID, newest copy's time, number of copies)`` for every computer with a copy, newest first."""
    out = []
    root = Path(drive_folder) / DRIVE_BACKUPS
    try:
        names = [e.name for e in os.scandir(root) if e.is_dir(follow_symlinks=False)]
    except OSError:
        return out
    for name in names:
        got = _list(root / name, name)
        if got:
            out.append((name, got[0].t, len(got)))
    return sorted(out, key=lambda r: -r[1])


def silent_for(shared: Path, computer: str, now: int) -> Optional[int]:
    """Seconds since ``computer``'s heartbeat was last written, or ``None`` if it has none. A new install may take
    over another computer's identity only after 24 hours of silence and the user's confirmation. A heartbeat that is
    there but can't be read counts as just written."""
    obj, status = files.read_json(exchange.heartbeat_file(Path(shared), computer))
    if status == files.JSON_MISSING:
        return None
    t = obj.get("last_seen_t") if obj else None
    return max(0, int(now) - t) if isinstance(t, int) else 0


def takeover_allowed(shared: Path, computer: str, now: int) -> bool:
    silent = silent_for(shared, computer, now)
    return silent is None or silent >= TAKEOVER_SILENT_S


def as_backup(copy: DriveCopy) -> B.BackupInfo:
    """A Drive copy shaped like a local backup, so recovery can use one routine for both. It has no manifest
    checksum; ``verify_zip`` still checks the zip, both databases and the row counts."""
    return B.BackupInfo(copy.name, copy.path, copy.t, copy.size, "", False, "drive")


def fetch(copy: DriveCopy, workdir: Path, extract_to: Path) -> B.Verified:
    """Read a copy (downloading it if it is online-only), check it and unpack it into ``extract_to``. Only this
    one file is read."""
    scratch = Path(workdir) / f"~drive-{secrets.token_hex(4)}"
    scratch.mkdir(parents=True, exist_ok=True)
    try:
        return B.verify_zip(copy.path, scratch, extract_to=extract_to)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


# ---------------------------------------------------------------------------------------------- writing the copy

class DriveBackups:
    """This computer's weekly copy. ``settings`` answers ``backup_to_drive``; ``space`` is optional (without it
    nothing waits for room)."""

    def __init__(self, local: B.Backups, drive_folder: Optional[Path], settings: Callable[[str], Any], *,
                 space: Optional[DriveSpace] = None, utc_offset: Callable[[], int] = lambda: 0,
                 on_event: Optional[Callable[[int, int, str], None]] = None):
        self.local = local
        self.drive = Path(drive_folder) if drive_folder is not None else None
        self._get = settings
        self.space = space
        self._utc_offset = utc_offset
        self._on_event = on_event

    @property
    def folder(self) -> Optional[Path]:
        return None if self.drive is None else self.drive / DRIVE_BACKUPS / self.local.computer

    # ---- state

    def _state(self) -> dict:
        got = self.local.extra(EXTRA_KEY)
        return got if isinstance(got, dict) else {}

    def own_copies(self) -> List[DriveCopy]:
        return [] if self.folder is None else _list(self.folder, self.local.computer)

    def enabled(self) -> bool:
        return bool(self._get("backup_to_drive")) and self.drive is not None

    def due(self, now: int) -> bool:
        if not self.enabled():
            return False
        st = self._state()
        retry = st.get("retry_at")
        if isinstance(retry, int) and now < retry:
            return False
        last = st.get("t")
        return not isinstance(last, int) or last < slot(now, self._utc_offset()) or last > now + 3600

    def next_due(self, now: int) -> Optional[int]:
        """When the next copy is due: the coming Sunday 03:00, or now if one is overdue."""
        if not self.enabled():
            return None
        if self.due(now):
            return now
        return slot(now, self._utc_offset()) + EVERY_S

    def _note(self, now: int, text: str, level: int = 0) -> None:
        log.info("%s", text)
        if self._on_event is not None:
            with contextlib.suppress(Exception):
                self._on_event(int(now), level, text)

    # ---- the job

    def run_scheduled(self, now: int, power_ok: Callable[[Optional[int]], bool]) -> B.Result:
        """The weekly job. ``power_ok(since)`` is the engine's ``heavy_ok``. Returns ``skipped``, ``held``,
        ``backed_up`` or ``failed``."""
        if not self.enabled():
            return B.Result("skipped", "off")
        if not self.due(now):
            return B.Result("skipped", "not due")
        if not power_ok(slot(now, self._utc_offset())):
            return B.Result("held", "waiting for power")
        assert self.drive is not None
        if not self.drive.parent.exists() and not self.drive.exists():
            return B.Result("held", "the Google Drive folder isn't available")
        if self.space is not None:
            if self.space.due(now):
                self.space.check(now, self._next_size())
            reason = self.space.blocks_drive_copy(now)
            if reason:
                self._note(now, f"Drive copy waits: {reason.lower()}")
                return B.Result("held", reason)
        return self.copy_now(now)

    def _next_size(self) -> int:
        last = self.local.last_good()
        return 0 if last is None else last.size

    def copy_now(self, now: int) -> B.Result:
        """Write a copy unless nothing changed since the previous one."""
        if self.drive is None:
            return B.Result("skipped", "off")
        if self.local.changed():  # make it current first (not skipped for power: the caller already checked)
            res = self.local.backup(now, "scheduled")
            if res.status == "failed":
                return B.Result("failed", f"no local backup could be made: {res.why}")
        src = self.local.last_good()
        if src is None:
            return B.Result("skipped", "no local backup yet")
        st = self._state()
        mine = self.own_copies()
        if st.get("source") == src.name and mine and mine[0].name == st.get("name"):
            self._remember(now, st)
            self._note(now, "Drive copy skipped, no changes")
            return B.Result("skipped", "no changes")
        tmp = self.local.folder / f"~{src.name}.drive.{secrets.token_hex(4)}.tmp"
        name = f"flickrsync-drive-{self.local.computer}-{B._stamp(now)}.zip"
        dest = self.folder / name  # type: ignore[operator]
        try:
            B.rewrite_without(src.path, tmp, DROP, {"copy": "drive", "t": int(now)})
            B.verify_zip(tmp, self.local.folder)
            sha = B._sha256(tmp)
            with files.atomic_writer(dest) as out, open(tmp, "rb") as f:
                shutil.copyfileobj(f, out, 1 << 20)
            if B._sha256(dest) != sha:
                B._unlink(dest)
                raise B.BackupError("the file in Google Drive doesn't match what was written")
        except (B.BackupError, OSError) as exc:
            return self._failed(now, exc)
        finally:
            B._unlink(tmp)
        removed = self._retain()
        self.local.set_extra(EXTRA_KEY, {"t": int(now), "source": src.name, "name": name, "bytes": dest.stat().st_size,
                                         "failures": 0})
        if self.space is not None:
            self.space.write_ok(now)
            self.space.check(now, self._next_size())  # "after each Google Drive backup copy"
        self._note(now, f"Drive copy {name} written" + (f", {removed} old removed" if removed else ""))
        return B.Result("backed_up", "drive", name)

    def _remember(self, now: int, st: dict) -> None:
        st = dict(st)
        st.update(t=int(now), failures=0)
        st.pop("retry_at", None)
        self.local.set_extra(EXTRA_KEY, st)

    def _failed(self, now: int, exc: BaseException) -> B.Result:
        st = self._state()
        st["failures"] = int(st.get("failures", 0)) + 1
        st["retry_at"] = int(now) + RETRY_AFTER_FAIL_S
        st["last_error"] = str(exc)[:200]
        self.local.set_extra(EXTRA_KEY, st)
        if self.space is not None and isinstance(exc, OSError):
            self.space.write_failed(now, exc)
        self._note(now, f"Drive copy failed: {exc}"[:200], level=2)
        return B.Result("failed", str(exc))

    def _retain(self) -> int:
        """Keep the 4 newest of our own copies. Only files named like ours are ever removed."""
        gone = self.own_copies()[KEEP:]
        for c in gone:
            B._unlink(c.path)
        return len(gone)

    # ---- what the dashboard shows

    def status(self, now: int) -> dict:
        st = self._state()
        mine = self.own_copies()
        return {"enabled": self.enabled(), "last": st.get("t"), "next": self.next_due(now), "count": len(mine),
                "bytes": sum(c.size for c in mine), "failures": int(st.get("failures", 0)),
                "last_error": st.get("last_error") if st.get("failures") else None}
