"""How many uploads run at once, and the speed cap (PLAN.md -> *Uploading*).

``Parallelism`` decides whether another upload may start. It has no threads and no
database: the uploader tells it what is running and what finished, and asks it before
each start.

* Setting **Automatic (up to 4)** starts at 2. Every 10 minutes it compares photos per
  hour at the current level with the level below it: one more is added only if the last
  step up made uploads at least 15% faster, the connection isn't saturated (the speed of each
  upload isn't falling) and the API allowance has room. It steps down when going up no
  longer helps; on any HTTP 429 or upload error it goes straight to 1 and climbs again after
  30 minutes; with a speed cap in force it stays at 1.
* A fixed setting (1 to 4) is kept as it is.
* Whatever the level: a file over 20 MB runs alone, at most 2 uploads read from a removable
  drive, and HEIC conversions run one at a time.

``SpeedLimiter`` paces the bytes of all uploads together to the cap (KB/s, 0 = none).

Standard library only; Python 3.14+.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import IO, Any, Callable, Dict, Optional, Sequence, Tuple

WINDOW_S = 600  #: how often the automatic level is judged
GAIN = 1.15  #: a step up must make uploads at least this much faster
SATURATED = 0.75  #: ... and each upload may not slow below this share of its earlier speed
COOLDOWN_S = 1800  #: after an error or a 429, back at 1 for this long
PROBE_BACKOFF_S = 3600  #: after a step down, don't try the next level again for this long unless level 1 is known
LARGE_BYTES = 20 << 20
REMOVABLE_MAX = 2
MAX_LEVEL = 4
START_LEVEL = 2


@dataclass(frozen=True)
class Job:
    size: int
    removable: bool = False
    heic: bool = False

    @property
    def large(self) -> bool:
        return self.size > LARGE_BYTES


class Parallelism:
    def __init__(self, setting: Callable[[], Any], cap_kbs: Callable[[], int] = lambda: 0,
                 api_room: Callable[[int], bool] = lambda level: True, *, heic_slots: Callable[[], int] = lambda: 1):
        self._setting = setting
        self._cap = cap_kbs
        self._api_room = api_room
        self._heic_slots = heic_slots
        self._lock = threading.RLock()
        self.level = START_LEVEL
        self._cooldown_until = 0
        self._probe_after = 0  # no probe up from an unmeasured level before this time
        self._rates: Dict[int, float] = {}  # photos an hour measured at each level
        self._speeds: Dict[int, float] = {}  # bytes a second of one upload at each level
        self._reset_window(None)

    def _reset_window(self, now: Optional[int]) -> None:
        self._start = now
        self._count = 0
        self._bytes = 0
        self._secs = 0.0
        self._dirty = False

    # ------------------------------------------------------------- the level

    def limit(self, now: int) -> int:
        """How many uploads may run at once right now."""
        setting = self._setting()
        if setting != "auto":
            return int(setting)
        if self._cap() > 0:
            return 1
        with self._lock:
            self._evaluate(now)
            return 1 if now < self._cooldown_until else self.level

    def current(self, now: int, large: bool = False, removable: bool = False) -> Optional[Tuple[int, Optional[float]]]:
        """What Settings says about Automatic: the level now and the photos an hour measured at it (None until a
        window has been judged there). None for a fixed setting. ``removable``: everything running is on external
        drives, which are held to ``REMOVABLE_MAX``. Only reads; never moves the level."""
        if self._setting() != "auto":
            return None
        with self._lock:
            if large or self._cap() > 0 or now < self._cooldown_until:
                return 1, None
            if removable and self.level > REMOVABLE_MAX:
                return REMOVABLE_MAX, None
            return self.level, self._rates.get(self.level)

    def _evaluate(self, now: int) -> None:
        if self._start is None:
            self._start = now
            return
        if now - self._start < WINDOW_S:
            return
        valid = not self._dirty and self._count >= 2
        elapsed = now - self._start
        count, size, secs = self._count, self._bytes, self._secs
        self._reset_window(now)
        if not valid:
            return
        rate = count * 3600.0 / elapsed
        speed = size / secs if secs > 0 else None
        level = self.level
        self._rates[level] = rate
        if speed is not None:
            self._speeds[level] = speed
        below_rate, below_speed = self._rates.get(level - 1), self._speeds.get(level - 1)
        if level > 1 and below_rate is not None and rate < below_rate * GAIN:
            self._set_level(level - 1)
            self._probe_after = now + PROBE_BACKOFF_S
        elif level < MAX_LEVEL and now >= self._cooldown_until:
            # At the start, level 1 was never measured (the level begins at 2): one probe up is judged against
            # level 2's own rate, and after a step down it isn't repeated for an hour (decision #85).
            probe = level > 1 and below_rate is None and now >= self._probe_after
            improved = level == 1 or probe or (below_rate is not None and rate >= below_rate * GAIN)
            saturated = below_speed is not None and speed is not None and speed < below_speed * SATURATED
            if improved and not saturated and self._api_room(level + 1):
                self._set_level(level + 1)

    def _set_level(self, level: int) -> None:
        self.level = level
        for above in [k for k in self._rates if k > level]:
            del self._rates[above]
        for above in [k for k in self._speeds if k > level]:
            del self._speeds[above]

    # ------------------------------------------------------------- the uploader's calls

    def allow(self, now: int, running: Sequence[Job], job: Job) -> bool:
        """May ``job`` start while ``running`` are in progress?"""
        n = len(running)
        if n >= self.limit(now):
            return False
        with self._lock:
            if job.large or any(r.large for r in running):
                self._dirty = True  # a big file makes this window's speeds meaningless
                if n:
                    return False
            if job.removable and sum(1 for r in running if r.removable) >= REMOVABLE_MAX:
                self._dirty = True
                return False
            if job.heic and sum(1 for r in running if r.heic) >= max(1, int(self._heic_slots())):
                return False
            return True

    def finished(self, now: int, job: Job, ok: bool, upload_s: float) -> None:
        """An upload ended. A 429 or an error sends the automatic level to 1 for 30 minutes."""
        with self._lock:
            if not ok:
                if self._setting() == "auto":
                    self._set_level(1)
                    self._cooldown_until = now + COOLDOWN_S
                    self._rates.clear()
                    self._speeds.clear()
                    self._reset_window(now)
                return
            if job.large:
                self._dirty = True
                return
            self._count += 1
            self._bytes += job.size
            self._secs += max(0.0, upload_s)

    def starved(self) -> None:
        """Nothing was waiting to upload, so this window says nothing about the level."""
        with self._lock:
            self._dirty = True


class SpeedLimiter:
    """Paces the bytes of every upload together to ``cap_kbs()`` KB/s (0 means no cap)."""

    def __init__(self, cap_kbs: Callable[[], int], clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        self._cap = cap_kbs
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._free_at = 0.0

    def take(self, nbytes: int) -> float:
        """Wait until ``nbytes`` may be sent. Returns how long it waited."""
        rate = int(self._cap()) * 1024
        if rate <= 0 or nbytes <= 0:
            return 0.0
        with self._lock:
            now = self._clock()
            start = max(now, self._free_at)
            self._free_at = start + nbytes / rate
        wait = start - now
        if wait > 0:
            self._sleep(wait)
        return max(0.0, wait)


class Throttled:
    """A read-only file wrapper that takes its bytes from a ``SpeedLimiter``."""

    def __init__(self, fileobj: IO[bytes], limiter: SpeedLimiter):
        self._f = fileobj
        self._limiter = limiter

    def read(self, n: int = -1) -> bytes:
        data = self._f.read(n)
        if data:
            self._limiter.take(len(data))
        return data
