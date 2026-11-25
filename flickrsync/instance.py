"""One FlickrSync per computer (PLAN.md -> *Build order* 8c, decision #91).

The single-instance lock is :class:`flickrsync.config.InstanceLock`: an exclusive lock the operating system
holds on ``flickrsync.lock``, so a crash never leaves it stuck. This module adds ``instance.json`` beside it
(process ID, start time, dashboard address) so a second launch can open the running copy's dashboard.

``instance.json`` is only ever trusted while the lock is held by somebody else. Whoever gets the lock
overwrites or removes it, so a file left by a crash is harmless.
"""
import os
import time
from pathlib import Path
from typing import Callable, Optional

from cedarwoodcommon import files

from . import config

INSTANCE_FILE = "instance.json"
PROBE_WAIT_S = 0.6  #: a normal launch retries this long, because a status probe holds the lock for an instant
RESTART_WAIT_S = 30  #: a re-launched copy waits this long for the old one to let go of the lock
_POLL_S = 0.25


class Instance:
    """The lock plus ``instance.json`` for one data folder."""

    def __init__(self, data_dir: Path, *, clock: Callable[[], float] = time.time,
                 sleep: Callable[[float], None] = time.sleep, pid: Optional[int] = None):
        self.data = Path(data_dir)
        self.path = self.data / INSTANCE_FILE
        self._lock = config.InstanceLock(self.data)
        self._clock = clock
        self._sleep = sleep
        self._pid = os.getpid() if pid is None else pid
        self._started = 0

    @property
    def held(self) -> bool:
        return self._lock.held

    def acquire(self, wait_s: float = 0.0) -> bool:
        """Take the lock, waiting up to ``wait_s`` seconds (the re-launch case). On success any ``instance.json``
        left over is removed, because it can only describe a copy that has ended."""
        end = self._clock() + wait_s
        while True:
            if self._lock.acquire():
                self._started = int(self._clock())
                self._remove()
                return True
            if self._clock() >= end:
                return False
            self._sleep(_POLL_S)

    def publish(self, dashboard_url: Optional[str]) -> None:
        """Write ``instance.json``. Only the holder of the lock may."""
        if not self.held:
            raise RuntimeError("publish needs the lock")
        files.atomic_write_json(self.path, {"v": 1, "pid": self._pid, "started_t": self._started,
                                            "dashboard_url": dashboard_url})

    def running(self) -> Optional[dict]:
        """What the running copy published, or ``{}`` if a copy is running but has published nothing readable
        (it is still starting). ``None`` if no copy holds the lock. Never call it while holding the lock."""
        if self.held:
            return None
        if self._lock.acquire():  # nobody has it
            self._lock.release()
            return None
        obj, _status = files.read_json(self.path)
        return obj if isinstance(obj, dict) else {}

    def release(self) -> None:
        if self.held:
            self._remove()
        self._lock.release()

    def _remove(self) -> None:
        try:
            self.path.unlink()
        except OSError:
            pass

    def __enter__(self) -> "Instance":
        if not self.acquire():
            raise config.ConfigError("FlickrSync is already running on this computer; close it first")
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()
