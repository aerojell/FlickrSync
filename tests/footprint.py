"""A model of how much space Google Drive holds for FlickrSync's files, including the replaced and deleted
versions it keeps for a while (decision #77; PLAN.md -> *Hidden space*). Test-only; it writes nothing.

Google Drive for desktop keeps a replaced or deleted file for up to 30 days (still to be checked on the
real Drive, so ``keep_days`` is a parameter), and those copies may count toward the account's storage.
A file that is rewritten every ``interval_s`` seconds therefore leaves ``keep_days / interval`` hidden
copies on top of the current one.

    files = [DriveFile("snapshot", 8 * MB, SNAPSHOT_EVERY_S), ...]
    model = drive_footprint(files, days=365)
    model.current, model.hidden      # bytes, at the end of the simulated time
"""
from dataclasses import dataclass
from typing import Iterable, List

MB = 1_000_000
DAY_S = 86_400


@dataclass(frozen=True)
class DriveFile:
    name: str
    size: int  #: bytes of one version
    interval_s: float  #: how often a new version is written (only while the file keeps changing)
    copies: int = 1  #: how many such files exist (one per computer, or per drive)


@dataclass(frozen=True)
class Footprint:
    current: int  #: bytes of the files as they are now
    hidden: int  #: bytes of replaced versions still kept at the end
    peak_hidden: int  #: the most hidden bytes at any time after the first full retention period
    writes: int  #: file changes Google Drive had to upload over the whole time

    @property
    def total(self) -> int:
        return self.current + self.hidden


def drive_footprint(files: Iterable[DriveFile], *, days: int = 365, keep_days: float = 30) -> Footprint:
    """Simulate ``days`` of every file being rewritten on its own schedule. A version replaced at time ``t``
    stays hidden until ``t + keep_days``. Writes are counted per day, so this is exact to a day."""
    files: List[DriveFile] = list(files)
    keep_s = keep_days * DAY_S
    current = sum(f.size * f.copies for f in files)
    writes = hidden = peak = 0
    for day in range(days + 1):
        t = day * DAY_S
        # every replacement made in (t - keep, t] is still kept; a file's first write replaces nothing
        hidden = 0
        for f in files:
            in_window = _writes_between(f.interval_s, t - keep_s, t)
            hidden += in_window * f.size * f.copies
        if t >= keep_s:
            peak = max(peak, hidden)
    for f in files:
        writes += _writes_between(f.interval_s, -1, days * DAY_S, first_counts=True) * f.copies
    return Footprint(current, hidden, peak, writes)


def _writes_between(interval_s: float, start: float, end: float, first_counts: bool = False) -> int:
    """Writes at 0, interval, 2*interval, ... that fall in ``(start, end]``. The write at 0 replaces nothing,
    so it only counts when ``first_counts``."""
    if interval_s <= 0:
        raise ValueError("interval_s must be positive")
    first = max(0 if first_counts else 1, int(start // interval_s) + 1)
    return max(0, int(end // interval_s) - first + 1)
