"""The local API's change feed (spec 12.7; PLAN.md -> *Local API for your other apps*; decision #182).

It remembers **which files changed**, not what they changed to: the API answers with each file's state as it is when
the app asks, as ``files/lookup`` would. It is kept in memory only (nothing is written to ``state.db``):

* at most :data:`MAX_ENTRIES` files, one entry each (a new change to a file replaces its old entry), kept at most
  :data:`MAX_AGE_S` seconds, a few MB;
* a cursor names this run of FlickrSync and a number, so a cursor from an earlier run can never match and always
  answers ``reset``; a number that has fallen off the end answers ``reset`` too;
* nothing is recorded until an app first asks for the feed (:meth:`ChangeFeed.start`), so a computer without such an
  app pays nothing;
* a change is shown to apps only once it is :data:`HOLD_S` old: a write outside a transaction is told while it is still
  being committed, and an app that read the file's state then would get the old one and never be told again;
* a waiting call is woken by :meth:`ChangeFeed.note` (a condition variable), not by polling. Each app has one waiting
  call; a new one ends the older;
* if changes were lost (a transaction too big to follow) every cursor answers ``reset`` (:meth:`ChangeFeed.lose_all`).
"""
from __future__ import annotations

import secrets
import threading
import time
from collections import OrderedDict
from typing import Callable, List, Optional, Tuple

from cedarwoodcommon import localapi as common

MAX_ENTRIES = 100_000
MAX_AGE_S = 7 * 24 * 3600
WAIT_S = 30.0
PAGE = 1000  #: most changes one call returns; ``more`` says there are others
HOLD_S = 0.2  #: a change is shown this long after it was noted (it is committed by then, and a burst comes as one answer)


class Cursor:
    """``c_<run>_<number>``: opaque to apps."""

    @staticmethod
    def make(run: str, number: int) -> str:
        return f"c_{run}_{number}"

    @staticmethod
    def parse(text: str) -> Optional[Tuple[str, int]]:
        parts = text.split("_")
        if len(parts) == 3 and parts[0] == "c" and parts[1].isalnum() and parts[2].isdigit() and len(text) <= 40:
            return parts[1], int(parts[2])
        return None


class ChangeFeed:
    def __init__(self, hook: Callable[[Optional[Callable[[int], None]], Optional[Callable[[], None]]], None],
                 clock: Callable[[], float] = time.time, *, max_entries: int = MAX_ENTRIES,
                 max_age: float = MAX_AGE_S, run: Optional[str] = None):
        self._hook = hook  # sets (or, with None, clears) what is told about a changed file, and about lost changes
        self.clock = clock
        self.run = run or secrets.token_hex(4)
        self.max_entries, self.max_age = max_entries, max_age
        # file ID -> (number, wall time for the 7 days, monotonic time for the hold), oldest first
        self._ring: "OrderedDict[int, Tuple[int, float, float]]" = OrderedDict()
        self._number = 0
        self._lost = 0  # the newest number that has been dropped: a cursor below it has missed something
        self._cond = threading.Condition()
        self._waiters = common.OneWaiter()
        self._started = False
        self._closed = False

    # ------------------------------------------------------------------------------------------------ recording

    def start(self) -> None:
        """Begin recording (the first time an app asks for the feed)."""
        with self._cond:
            if self._started:
                return
            self._started = True
            self._hook(self.note, self.lose_all)  # inside the lock: a second caller never reads a cursor before this

    def note(self, file_id: int) -> None:
        """A file changed (called by the database after the change is committed)."""
        now = self.clock()
        with self._cond:
            self._number += 1
            self._ring.pop(file_id, None)
            self._ring[file_id] = (self._number, now, time.monotonic())
            self._trim(now)
            self._cond.notify_all()

    def lose_all(self) -> None:
        """Changes were lost (a transaction touched more files than can be followed): every cursor handed out so far
        answers ``reset``."""
        with self._cond:
            self._number += 1
            self._lost = self._number
            self._cond.notify_all()

    def _trim(self, now: float) -> None:
        while self._ring:
            fid, (number, t, _m) = next(iter(self._ring.items()))
            if len(self._ring) <= self.max_entries and now - t < self.max_age:
                break
            del self._ring[fid]
            self._lost = max(self._lost, number)

    def close(self) -> None:
        """FlickrSync is stopping: end every waiting call."""
        with self._cond:
            self._closed = True
            self._cond.notify_all()
        self._hook(None, None)

    # --------------------------------------------------------------------------------------------------- reading

    @property
    def number(self) -> int:
        return self._number

    def cursor(self, number: Optional[int] = None) -> str:
        return Cursor.make(self.run, self._number if number is None else number)

    def check(self, text: str) -> Optional[int]:
        """The number a cursor stands for, or ``None`` if the app must start again (an earlier run, or too old)."""
        got = Cursor.parse(text)
        if got is None or got[0] != self.run:
            return None
        with self._cond:
            self._trim(self.clock())
            return got[1] if self._lost <= got[1] <= self._number else None

    def valid(self, number: int) -> bool:
        with self._cond:
            return self._lost <= number <= self._number

    def since(self, number: int) -> Tuple[List[int], bool, int]:
        """``(file IDs oldest change first, more, the number to continue from)`` for the changes after ``number``,
        at most :data:`PAGE` of them."""
        shown = time.monotonic() - HOLD_S
        with self._cond:
            newer: List[Tuple[int, int]] = []
            for fid, (n, _t, m) in reversed(self._ring.items()):
                if n <= number:
                    break
                newer.append((n, fid, m))
        newer.reverse()
        newer = [(n, fid) for n, fid, m in newer if m <= shown]  # the newest are the ones still held back
        page = newer[:PAGE]
        return [fid for _n, fid in page], len(newer) > PAGE, (page[-1][0] if page else number)

    def begin(self, app: str):
        """Start one waiting call for ``app``; an older one of the same app ends at once."""
        ticket = self._waiters.begin(app)
        with self._cond:
            self._cond.notify_all()  # so the older call notices it was superseded now
        return ticket

    def end(self, app: str, ticket) -> None:
        self._waiters.end(app, ticket)

    def wait(self, ticket, number: int, timeout: float = WAIT_S) -> str:
        """Block until something shown is newer than ``number``, or the changes were lost (both ``"changed"``), the time
        is up (``"timeout"``), a newer call of the same app began (``"superseded"``), or FlickrSync is stopping
        (``"closed"``)."""
        deadline = time.monotonic() + timeout
        with self._cond:
            while True:
                if ticket.superseded.is_set():
                    return "superseded"
                if self._closed:
                    return "closed"
                if self._lost > number:
                    return "changed"
                now = time.monotonic()
                held = None  # when the oldest newer change is shown
                for _fid, (n, _t, m) in reversed(self._ring.items()):
                    if n <= number:
                        break
                    held = m
                if held is not None and held + HOLD_S <= now:
                    return "changed"
                left = deadline - now
                if left <= 0:
                    return "timeout"
                self._cond.wait(left if held is None else min(left, held + HOLD_S - now))

    def __len__(self) -> int:
        return len(self._ring)
