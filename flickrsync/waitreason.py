"""Why nothing is uploading right now, in one short line for the status bar (PLAN.md -> *Dashboard*, decision #302).

Read only. It runs on every dashboard poll, so it reads the running totals and at most a few hundred rows.
The first case that is true wins; the order is the one in ``docs/mockup/WaitingWhy.dc.html``.
"""
from __future__ import annotations

from typing import Any, Collection, Dict, Iterable, Optional, Tuple

from flickrsync.db import MODE, STATUS
from flickrsync.uploader import BLOCK_FULL, BLOCK_LOGIN, BLOCK_SECURE

_UPLOAD_WORK = (STATUS.QUEUED, STATUS.CLAIMED, STATUS.UPLOADING)
_BLOCKED = {BLOCK_FULL: "your Flickr upload limit is reached",
            BLOCK_LOGIN: "Flickr rejected the login. Connect again on Setup",
            BLOCK_SECURE: BLOCK_SECURE}


def files(n: int) -> str:
    return f"{n:,} file{'' if n == 1 else 's'}"


def _minutes(seconds: float) -> int:
    return max(1, int(-(-seconds // 60)))


class _Counts:
    """Files by status on folders that are there, and the work left on drives that aren't."""

    def __init__(self, services: Any):
        jobs = getattr(services, "jobs", None)
        self.offline: Collection[int] = set(jobs.offline) if jobs is not None else set()
        self.here: Dict[int, int] = {}
        self.away = self.total = 0
        self.uploading = 0  # wherever the file is: its answer comes from Flickr, not from the drive
        for fid, status, n in services.db.con.execute("SELECT folder_id, status, sum(n) FROM totals GROUP BY 1, 2"):
            if status == STATUS.UPLOADING:
                self.uploading += n
            if fid in self.offline and status < STATUS.PROBLEM:
                self.away += n
                continue
            self.total += n
            self.here[status] = self.here.get(status, 0) + n

    def of(self, statuses: Iterable[int]) -> int:
        return sum(self.here.get(s, 0) for s in statuses)


class _Later:
    """Files here that wait for another try, by status. Looks up only those files, never the whole queue."""

    def __init__(self, services: Any, counts: _Counts, now: int):
        uploader = services.uploader  # one read: the engine can set it to None meanwhile
        self.files: Dict[int, int] = uploader.put_off(now) if uploader is not None else {}
        self.by_status: Dict[int, Tuple[int, int]] = {}  # status -> (files, next try)
        if not self.files or not counts.of((STATUS.PENDING, *_UPLOAD_WORK)):
            return
        for i, status, folder in services.db.con.execute(
                "SELECT f.id, f.status, d.folder_id FROM files f JOIN dirs d ON d.id = f.dir_id "
                f"WHERE f.id IN ({','.join('?' * len(self.files))})", tuple(self.files)):
            if folder not in counts.offline:
                n, t = self.by_status.get(status, (0, self.files[i]))
                self.by_status[status] = (n + 1, min(t, self.files[i]))

    def all_of(self, counts: _Counts, statuses: Tuple[int, ...]) -> Optional[Tuple[int, int]]:
        """``(files, next try)`` when every file here in these statuses waits for another try, else ``None``."""
        found = [self.by_status[s] for s in statuses if s in self.by_status]
        n = sum(f[0] for f in found)
        return (n, min(f[1] for f in found)) if n and n >= counts.of(statuses) else None


def blocked(services: Any) -> Optional[str]:
    """What follows *Paused:* when Flickr itself stopped the uploads, else ``None``."""
    uploader = services.uploader
    block = uploader.block if uploader is not None else None
    return None if block is None else _BLOCKED.get(block, block)


def before_start(services: Any) -> Optional[str]:
    """What follows *Not started \u00b7*, or ``None`` when only **Start upload now** is left. Files on an unplugged
    drive don't hold that back."""
    now = int(services.clock())
    counts = _Counts(services)
    return _checking(services, counts, _Later(services, counts, now), now) or _new_folders(services, counts)


def _pictures(until: int, now: int) -> str:
    return f"Flickr\u2019s pictures aren\u2019t loading: next try in {_minutes(until - now)} min"


def _checking(services: Any, counts: _Counts, later: _Later, now: int) -> Optional[str]:
    """*checking files: 120 of 4,000*, or what checking waits for; ``None`` when no file is left to check."""
    left = counts.of((STATUS.PENDING,))
    if not left or later.all_of(counts, (STATUS.PENDING,)) is not None:
        return None
    uploader = services.uploader
    until = uploader.matcher.held_until(now, checking=True) if uploader is not None else None
    if until is not None:
        return _pictures(until, now)
    done = f"{counts.total - left:,} of {counts.total:,}"
    if services.engine.held_on_battery("check"):
        return f"checking waits for mains power: {done} done"
    return f"checking files: {done}"


def _new_folders(services: Any, counts: _Counts) -> Optional[str]:
    new = [r[0] for r in services.db.con.execute(
        "SELECT id FROM folders WHERE scan_t IS NULL AND mode != ?", (MODE.REQUESTED,)) if r[0] not in counts.offline]
    if not new:
        return None
    return "looking for files in a new folder" if len(new) == 1 else f"looking for files in {len(new)} new folders"


def reason(services: Any) -> str:
    """What follows *Running \u00b7* while no upload is running."""
    now = int(services.clock())
    uploader = services.uploader
    counts = _Counts(services)
    later = _Later(services, counts, now)
    until = uploader.held_until(now) if uploader is not None and counts.of((STATUS.QUEUED,)) else None
    if until is not None:
        return _pictures(until, now)
    text = _checking(services, counts, later, now)
    if text is not None:
        return text
    if uploader is not None:
        n = uploader.unclaimed(counts.offline, later.files)
        if n:
            return f"preparing {files(n)}"
        left = uploader.settling_left(now)
        if left is not None:
            return f"waiting {_minutes(left)} min so computers don't upload twice"
    work = counts.of(_UPLOAD_WORK)
    if work and services.budget_wait(now) > 0:
        return "waiting for this hour\u2019s Flickr calls"
    chosen = (STATUS.QUEUED, STATUS.CLAIMED)
    if counts.of(chosen) and later.all_of(counts, chosen) is None:
        return f"preparing {files(counts.of(chosen))}"
    lost = uploader.lost() if uploader is not None and counts.uploading else 0
    if lost:
        return f"checking whether {files(lost)} arrived on Flickr"
    again = later.all_of(counts, (STATUS.PENDING, *_UPLOAD_WORK))
    if again is not None:
        return f"trying {files(again[0])} again in {_minutes(again[1] - now)} min"
    if work:
        return f"preparing {files(work)}"
    new = _new_folders(services, counts)
    if new is not None:
        return new
    if counts.away:
        return f"{files(counts.away)} {'waits' if counts.away == 1 else 'wait'} for an unplugged drive"
    n = counts.of((STATUS.REVIEW,))
    if n:
        return f"{files(n)} {'waits' if n == 1 else 'wait'} for you in Review"
    n = counts.of((STATUS.PROBLEM,))
    if n:
        return f"{files(n)} couldn\u2019t be uploaded"
    return "up to date"
