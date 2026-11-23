"""The API budget (PLAN.md -> *Multiple computers (n)* -> *API budget sharing*).

All computers share one Flickr API key, and Flickr allows 3,600 calls an hour
for it. Together they stay under ``BUDGET`` = 2,500. This module has two parts,
both pure (no files, no clock of their own, so they're easy to test):

* :class:`CallCounter`: calls made in the rolling past hour, in 60 one-minute
  buckets, so memory is fixed whatever the call rate.
* :func:`allowances`: every computer's share, worked out the same way on every
  computer from the heartbeats they have all read.
"""

from dataclasses import dataclass
from typing import Dict, Iterable, List

BUDGET = 2500  #: calls an hour, all computers together
RESERVE_MAX = 200  #: an idle computer keeps up to this many calls ready (R = min(200, F / 2))
ONLINE_S = 600  #: a heartbeat under 10 minutes old means online
HOUR_S = 3600
UNREACHABLE_CALLS = 300  #: calls an hour while the shared folder can't be reached (catalog refreshes only)
WARN_COMPUTERS = 10  #: above this the dashboard warns that shares are getting small
_BUCKETS = 60
_BUCKET_S = 60


class CallCounter:
    """Calls in the rolling past hour, in one-minute buckets (so a call is
    forgotten between 59 and 60 minutes after it was made, never earlier)."""

    def __init__(self) -> None:
        self._counts: List[int] = [0] * _BUCKETS
        self._minutes: List[int] = [-1] * _BUCKETS  #: which minute each bucket holds

    def add(self, now: int, calls: int = 1) -> None:
        minute = now // _BUCKET_S
        i = minute % _BUCKETS
        if self._minutes[i] != minute:
            self._minutes[i], self._counts[i] = minute, 0
        self._counts[i] += calls

    def last_hour(self, now: int) -> int:
        minute = now // _BUCKET_S
        return sum(c for c, m in zip(self._counts, self._minutes) if 0 <= minute - m < _BUCKETS)


@dataclass(frozen=True)
class Peer:
    """What a computer's heartbeat says about its API use."""

    id: str
    last_seen_t: int
    calls_hour: int  #: calls it made in the hour before it wrote the heartbeat
    busy: bool  #: it has work queued

    def online(self, now: int) -> bool:
        return 0 <= now - self.last_seen_t < ONLINE_S


def _reserve(fair: float) -> float:
    return min(RESERVE_MAX, fair / 2)


def allowances(me: str, used_by_me: int, peers: Iterable[Peer], me_busy: bool, now: int,
               budget: int = BUDGET, peers_fresh: bool = True) -> Dict[str, float]:
    """Each online computer's allowance, in calls an hour, as this computer works it out.

    ``peers`` are the other computers' heartbeats (this computer's own entry,
    if there is one, is ignored: ``used_by_me`` and ``me_busy`` are fresher).

    * Fair share ``F`` = budget / n, n = online computers (this one included).
    * An idle computer keeps ``max(calls it used, R)``, ``R = min(200, F / 2)``.
    * What idle computers leave unused is split equally among the busy ones, so
      the allowances never add up to more than the budget.
    * A computer that is no longer online (stale heartbeat) isn't counted in n, but
      calls it made in the last hour still count against the budget until they age out.
    """
    others = [p for p in peers if p.id != me]
    online = [p for p in others if p.online(now)]
    offline_used = sum(p.calls_hour for p in others if not p.online(now) and 0 <= now - p.last_seen_t < HOUR_S)
    n = len(online) + 1
    fair = budget / n
    keep: Dict[str, float] = {}
    busy: List[str] = []
    for pid, used, is_busy in [(me, used_by_me, me_busy)] + [(p.id, p.calls_hour, p.busy) for p in online]:
        if is_busy:
            busy.append(pid)
        else:
            keep[pid] = min(fair, max(used, _reserve(fair)))
    if not peers_fresh:
        # Just started: assume everyone is busy until fresh heartbeats have been read.
        return {me: fair}
    pool = sum(fair - k for k in keep.values()) - offline_used
    out = dict(keep)
    for pid in busy:
        out[pid] = max(0.0, fair + pool / len(busy))
    return out


def my_allowance(me: str, used_by_me: int, peers: Iterable[Peer], me_busy: bool, now: int,
                 budget: int = BUDGET, peers_fresh: bool = True) -> int:
    """This computer's allowance, as a whole number of calls an hour."""
    return int(allowances(me, used_by_me, peers, me_busy, now, budget, peers_fresh)[me])


def calls_left(allowance: int, used_by_me: int) -> int:
    return max(0, allowance - used_by_me)


def unreachable_allowance(me: str, peers: Iterable[Peer], now: int, budget: int = BUDGET) -> int:
    """While the shared folder can't be reached: ``min(300, F)``, using the last known n."""
    n = 1 + sum(1 for p in peers if p.id != me and p.online(now))
    return int(min(UNREACHABLE_CALLS, budget / n))


def crowded(peers: Iterable[Peer], me: str, now: int) -> bool:
    """More than 10 computers online: shares are getting small (a dashboard warning)."""
    return 1 + sum(1 for p in peers if p.id != me and p.online(now)) > WARN_COMPUTERS
