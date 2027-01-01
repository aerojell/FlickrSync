"""Why nothing is uploading right now, in one short line for the status bar (PLAN.md -> *Dashboard*, decision #302).

Read only. It runs on every dashboard poll, so it reads the running totals and at most a few hundred rows.
The first case that is true wins; the order is the one in ``docs/mockup/WaitingWhy.dc.html``.
"""
from __future__ import annotations

from typing import Any, Collection, Dict, Iterable, Optional, Tuple

from flickrsync.db import MODE, STATUS, WORKING_MAX

_UPLOAD_WORK = (STATUS.QUEUED, STATUS.CLAIMED, STATUS.UPLOADING)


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
        for fid, status, n in services.db.con.execute("SELECT folder_id, status, sum(n) FROM totals GROUP BY 1, 2"):
            if fid in self.offline and status < STATUS.PROBLEM:
                self.away += n
                continue
            self.total += n
            self.here[status] = self.here.get(status, 0) + n

    def of(self, statuses: Iterable[int]) -> int:
        return sum(self.here.get(s, 0) for s in statuses)


def _put_off(services: Any, counts: _Counts, later: Dict[int, int], statuses: Tuple[int, ...]
             ) -> Optional[Tuple[int, int]]:
    """``(files, next try)`` when every file here in these statuses waits for another try, else ``None``."""
    if not later:
        return None
    away = sorted(counts.offline)
    not_away = f"AND d.folder_id NOT IN ({','.join('?' * len(away))}) " if away else ""
    ids = [r[0] for r in services.db.con.execute(
        "SELECT f.id FROM files f JOIN dirs d ON d.id = f.dir_id "
        f"WHERE f.status <= {WORKING_MAX} AND f.status IN ({','.join('?' * len(statuses))}) {not_away}LIMIT ?",
        (*statuses, *away, len(later) + 1))]
    if not ids or any(i not in later for i in ids):
        return None
    return len(ids), min(later[i] for i in ids)


def checking(services: Any) -> Optional[str]:
    """*checking files: 120 of 4,000*, or that it waits for mains power; ``None`` when no file is left to check."""
    counts = _Counts(services)
    return _checking(services, counts, _later(services, int(services.clock())))


def _later(services: Any, now: int) -> Dict[int, int]:
    uploader = services.uploader
    return uploader.put_off(now) if uploader is not None else {}


def _checking(services: Any, counts: _Counts, later: Dict[int, int]) -> Optional[str]:
    left = counts.of((STATUS.PENDING,))
    if not left or _put_off(services, counts, later, (STATUS.PENDING,)) is not None:
        return None
    done = f"{counts.total - left:,} of {counts.total:,}"
    if services.engine.held_on_battery("check"):
        return f"checking waits for mains power: {done} done"
    return f"checking files: {done}"


def reason(services: Any) -> str:
    """What follows *Running ·* while no upload is running."""
    now = int(services.clock())
    uploader = services.uploader  # one read: the engine can set it to None meanwhile
    counts = _Counts(services)
    later = _later(services, now)
    text = _checking(services, counts, later)
    if text is not None:
        return text
    if uploader is not None:
        n = uploader.unclaimed(counts.offline, later)
        if n:
            return f"preparing {files(n)}"
        left = uploader.settling_left(now)
        if left is not None:
            return f"waiting {_minutes(left)} min so computers don't upload twice"
    work = counts.of(_UPLOAD_WORK)
    if work and services.budget_wait(now) > 0:
        return "waiting for this hour\u2019s Flickr calls"
    again = _put_off(services, counts, later, (STATUS.PENDING, *_UPLOAD_WORK))
    if again is not None:
        return f"trying {files(again[0])} again in {_minutes(again[1] - now)} min"
    if work:
        return f"preparing {files(work)}"
    new = [r[0] for r in services.db.con.execute(
        "SELECT id FROM folders WHERE scan_t IS NULL AND mode != ?", (MODE.REQUESTED,)) if r[0] not in counts.offline]
    if new:
        return "looking for files in a new folder" if len(new) == 1 else f"looking for files in {len(new)} new folders"
    if counts.away:
        return f"{files(counts.away)} {'waits' if counts.away == 1 else 'wait'} for an unplugged drive"
    n = counts.of((STATUS.REVIEW,))
    if n:
        return f"{files(n)} {'waits' if n == 1 else 'wait'} for you in Review"
    n = counts.of((STATUS.PROBLEM,))
    if n:
        return f"{files(n)} couldn\u2019t be uploaded"
    return "up to date"
