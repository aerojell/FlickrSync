"""The memory watch: when has FlickrSync used too much for too long? (PLAN.md -> *Memory*, decision #78.)

Pure decisions, no threads. The engine's ``memory`` job calls :meth:`MemoryWatch.sample` once a minute.

* Above ``LIMIT_BYTES`` (400 MB) for ``HOLD_S`` (10 minutes) in a row, a restart is due. Dropping below the
  limit, or a reading that can't be made, starts the count again.
* No second restart within ``COOLDOWN_S`` (1 hour) of the last one.
* Three restarts within 24 hours are a Problem that shows the memory figures: a real leak.
* The restart times (at most three kept) live in a small JSON file in the data folder, written atomically,
  so they survive the restart itself. Nothing else is kept: the watch holds a few numbers, never a history.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable, List, Optional

from cedarwoodcommon import files, memory

MB = 1024 * 1024
LIMIT_BYTES = 400 * MB
HOLD_S = 10 * 60
COOLDOWN_S = 3600
WINDOW_S = 24 * 3600
PROBLEM_AFTER = 3  #: restarts in the window that become a Problem
FILE_NAME = "memory-restarts.json"


class MemoryWatch:
    def __init__(self, path: Optional[Path] = None, *, reader: Callable[[], Optional[int]] = memory.used_bytes,
                 limit: int = LIMIT_BYTES, hold_s: int = HOLD_S, cooldown_s: int = COOLDOWN_S):
        self._path = Path(path) if path is not None else None
        self._reader = reader
        self.limit = limit
        self.hold_s = hold_s
        self.cooldown_s = cooldown_s
        self.last_bytes: Optional[int] = None
        self._above_since: Optional[int] = None
        self._restarts: List[list] = self._load()  # [[time, MB at the time], ...], oldest first

    # ---- the restart history

    def _load(self) -> List[list]:
        if self._path is None:
            return []
        data, status = files.read_json(self._path)
        if status != "ok" or not isinstance(data, dict):
            return []
        out = []
        for item in data.get("restarts", []):
            if isinstance(item, list) and len(item) == 2 and all(isinstance(x, int) for x in item):
                out.append(item)
        return out[-PROBLEM_AFTER:]

    def _save(self) -> None:
        if self._path is None:
            return
        try:
            files.atomic_write_json(self._path, {"v": 1, "restarts": self._restarts})
        except OSError:
            pass  # the history is a convenience; losing it must never stop a restart

    def restarts(self, now: int) -> List[list]:
        """Restarts in the last 24 hours as ``[time, MB]``."""
        return [r for r in self._restarts if 0 <= now - r[0] < WINDOW_S]

    def record_restart(self, now: int) -> None:
        mb = (self.last_bytes or 0) // MB
        self._restarts = (self.restarts(now) + [[int(now), int(mb)]])[-PROBLEM_AFTER:]
        self._above_since = None
        self._save()

    # ---- decisions

    def sample(self, now: int) -> bool:
        """Read memory use now. Returns True when a restart is due."""
        used = self._reader()
        self.last_bytes = used
        if used is None or used <= self.limit:
            self._above_since = None
            return False
        if self._above_since is None or now < self._above_since:  # first time above, or the clock went back
            self._above_since = now
        if now - self._above_since < self.hold_s:
            return False
        last = self._restarts[-1][0] if self._restarts else None
        return not (last is not None and 0 <= now - last < self.cooldown_s)

    def problem(self, now: int) -> Optional[str]:
        """Text for the Problems list, or ``None``."""
        recent = self.restarts(now)
        if len(recent) < PROBLEM_AFTER:
            return None
        figures = ", ".join(f"{mb} MB" for _, mb in recent)
        return (f"FlickrSync restarted itself {len(recent)} times in 24 hours because it used more than "
                f"{self.limit // MB} MB (at {figures}). That points to a memory leak.")
