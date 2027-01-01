"""Upload statistics, recorded as files are processed, and the time estimate that reads them
(PLAN.md -> *Upload statistics and time estimate*, decision #82).

One row in ``upload_stats`` per file that reached a final outcome here: uploaded, found to be
already on Flickr, skipped for another reason, or failed. The raw rows are rolled up by the nightly
housekeeping in ``db.py``.

:class:`ActivityClock` writes ``activity_hours`` (how each hour was spent) and :class:`Estimator` turns the last
7 days of statistics and the last 14 days of activity into the time to finish.

Standard library only; Python 3.14+.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Collection, Dict, List, Optional, Tuple

from flickrsync.db import KIND, REASON, STATUS, Database

UPLOADED, ON_FLICKR, OTHER_SKIP, ERROR = 0, 1, 2, 3

#: Skips that mean "this content is already on Flickr" (another computer's upload counts: it is there).
_ON_FLICKR_REASONS = frozenset({REASON.ON_FLICKR, REASON.BY_OTHER, REASON.MARKED_SAME})


def outcome_for(status: int, reason: Optional[int]) -> Optional[int]:
    """The statistics outcome of a file's new status, or ``None`` if it isn't final (still waiting, in Review)."""
    if status == STATUS.UPLOADED:
        return UPLOADED
    if status == STATUS.PROBLEM:
        return ERROR
    if status == STATUS.SKIPPED and reason != REASON.CLAIMED_BY_OTHER:  # that one is only deferred (#160)
        return ON_FLICKR if reason in _ON_FLICKR_REASONS else OTHER_SKIP
    return None


def record(database: Database, now: int, kind: Optional[int], size: int, outcome: int, *,
           hash_ms: Optional[int] = None, check_ms: Optional[int] = None, upload_ms: Optional[int] = None,
           wait_ms: Optional[int] = None, cap_kbs: int = 0) -> None:
    """Add one statistics row. ``upload_ms`` is the time to send the bytes; ``wait_ms`` is the time
    after that until Flickr answered (its processing)."""
    with database.transaction() as con:
        con.execute("INSERT INTO upload_stats (t, kind, size, outcome, hash_ms, check_ms, upload_ms, wait_ms, cap_kbs) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (now, KIND.video if kind == KIND.video else KIND.photo, size, outcome, hash_ms, check_ms,
                     upload_ms, wait_ms, cap_kbs))


# ----------------------------------------------------------------------------------------------- activity

#: The states the engine reports, and the ``activity_hours`` column each is booked into.
RUNNING, IDLE, PAUSED, ALLOWANCE, SHARED = "running", "idle", "paused", "allowance", "shared"
_COLUMNS = {RUNNING: "running_s", IDLE: "idle_s", PAUSED: "paused_s", ALLOWANCE: "allowance_s",
            SHARED: "shared_s"}
_COLUMN_ORDER = ("running_s", "idle_s", "paused_s", "allowance_s", "shared_s", "off_s")
GAP_S = 120  #: no tick for this long means the computer was off or asleep, or the app was closed
FLUSH_S = 300
_LAST_KEY = "activity_last_t"
_MAX_GAP_S = 90 * 86400


class ActivityClock:
    """Books the seconds between the engine's ticks into the hour they fall in. ``tick(now, state)`` says what the
    app is doing *now*; the time since the previous tick is booked to the previous tick's state. A gap longer than
    ``gap_s`` (computer off or asleep, app closed, also across a restart) is booked as off. Held in memory and
    written every 5 minutes and on :meth:`close`, so a crash loses at most 5 minutes."""

    def __init__(self, database: Database, *, flush_s: int = FLUSH_S, gap_s: int = GAP_S):
        self.db = database
        self.flush_s, self.gap_s = flush_s, gap_s
        self._lock = threading.Lock()
        self._hours: Dict[int, Dict[str, float]] = {}
        self._last_t: Optional[float] = None
        self._last_state: Optional[str] = None
        self._flushed_t: Optional[float] = None
        try:
            saved = database.get_state(_LAST_KEY)
            self._resume_t: Optional[int] = int(saved) if saved is not None else None
        except (TypeError, ValueError):
            self._resume_t = None

    def _book(self, column: str, start: float, end: float) -> None:
        t = start
        while t < end:
            hour = int(t // 3600)
            stop = min(end, (hour + 1) * 3600)
            slot = self._hours.setdefault(hour, {})
            slot[column] = slot.get(column, 0.0) + (stop - t)
            t = stop

    def tick(self, now: float, state: str) -> None:
        if state not in _COLUMNS:
            raise ValueError(f"unknown activity state {state!r}")
        with self._lock:
            if self._last_t is None:  # first tick of this run: what happened since the last run ended?
                if self._resume_t is not None and self.gap_s < now - self._resume_t <= _MAX_GAP_S:
                    self._book("off_s", self._resume_t, now)
                self._resume_t = None
            elif now < self._last_t:  # the clock went back: nothing can be booked for that stretch
                pass
            elif now - self._last_t > self.gap_s:
                self._book("off_s", self._last_t, now)
            else:
                self._book(_COLUMNS[self._last_state or IDLE], self._last_t, now)
            self._last_t, self._last_state = now, state
            if self._flushed_t is None:
                self._flushed_t = now
            elif now - self._flushed_t >= self.flush_s or now < self._flushed_t:
                self._flush(now)

    def _flush(self, now: float) -> None:
        whole: List[Tuple[int, Dict[str, int]]] = []
        for hour, cols in list(self._hours.items()):
            ints = {c: int(v) for c, v in cols.items() if int(v) > 0}
            for c in cols:
                cols[c] -= int(cols[c])  # the fraction stays in memory
            if ints:
                whole.append((hour, ints))
        for hour in [h for h, c in self._hours.items() if not any(c.values())]:
            del self._hours[hour]
        self._flushed_t = now
        sets = ", ".join(f"{c} = {c} + excluded.{c}" for c in _COLUMN_ORDER)
        with self.db.transaction() as con:
            for hour, ints in whole:
                con.execute(f"INSERT INTO activity_hours (hour, {', '.join(_COLUMN_ORDER)}) "
                            f"VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (hour) DO UPDATE SET {sets}",
                            (hour, *[ints.get(c, 0) for c in _COLUMN_ORDER]))
            self.db.set_state(_LAST_KEY, str(int(now)))

    def close(self, now: Optional[float] = None) -> None:
        """Book the last stretch and write everything (clean shutdown)."""
        with self._lock:
            t = time.time() if now is None else now
            if self._last_t is not None and self._last_state is not None and self._last_t <= t:
                if t - self._last_t <= self.gap_s:
                    self._book(_COLUMNS[self._last_state], self._last_t, t)
                self._last_t = t
            self._flush(t)


# ----------------------------------------------------------------------------------------------- the estimate

DAY_S = 86400
SPEED_WINDOW_S = 7 * DAY_S
RUN_WINDOW_S = 14 * DAY_S
HALF_LIFE_S = 2 * DAY_S
MIN_UPLOADS = 20
MIN_RUNNING_S = 3600
SHORT_S = 3600  #: with less uploading left than this, the time is shown and not a date (decision #302)
MIN_SHARE_ROWS = 20  #: fewer rows of one kind than this: use both kinds together
CALLS_PER_UPLOAD = 2
MIN_ACTIVE_HOURS = 6  #: for the range
ACTIVE_HOUR_S = 600
MAX_CONCURRENCY = 4
PER_DAY = 5

READY, ESTIMATING, NOTHING_LEFT = "ready", "estimating", "nothing_left"


@dataclass
class Fit:
    """``seconds = files * overhead_s + bytes * s_per_byte``."""
    overhead_s: float
    s_per_byte: float
    n: int = 0

    def seconds(self, files: float, size: float) -> float:
        return files * self.overhead_s + size * self.s_per_byte

    @property
    def speed_bps(self) -> Optional[float]:
        return 1.0 / self.s_per_byte if self.s_per_byte > 0 else None


def fit_line(points: List[Tuple[float, float, float]]) -> Optional[Fit]:
    """Weighted least squares of seconds on size over ``(size, seconds, weight)`` points. When the sizes don't
    vary, or the line has a negative slope or overhead, a plain seconds-per-byte ratio (or a line through the
    origin) is used instead."""
    pts = [p for p in points if p[2] > 0]
    if not pts:
        return None
    sw = sum(w for _, _, w in pts)
    mx = sum(w * x for x, _, w in pts) / sw
    my = sum(w * y for _, y, w in pts) / sw
    sxx = sum(w * (x - mx) ** 2 for x, _, w in pts)
    sxy = sum(w * (x - mx) * (y - my) for x, y, w in pts)
    if len(pts) >= 3 and sxx > 1e-9 * max(mx * mx, 1.0) * sw:
        b = sxy / sxx
        a = my - b * mx
        if b > 0 and a >= 0:
            return Fit(a, b, len(pts))
        if b > 0:  # negative overhead: a line through the origin
            b0 = sum(w * x * y for x, y, w in pts) / sum(w * x * x for x, _, w in pts)
            return Fit(0.0, b0, len(pts))
    sx = sum(w * x for x, _, w in pts)
    if sx <= 0:
        return Fit(my, 0.0, len(pts))
    return Fit(0.0, sum(w * y for _, y, w in pts) / sx, len(pts))


def percentile(values: List[float], q: float) -> float:
    v = sorted(values)
    pos = (len(v) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (pos - lo)


@dataclass
class Work:
    """Files still to do, per kind: not yet checked (``pending``) and checked but waiting to upload (``queued``)."""
    pending_n: List[int] = field(default_factory=lambda: [0, 0])
    pending_bytes: List[int] = field(default_factory=lambda: [0, 0])
    queued_n: List[int] = field(default_factory=lambda: [0, 0])
    queued_bytes: List[int] = field(default_factory=lambda: [0, 0])

    def add(self, kind: Optional[int], status: int, n: int, size: int) -> None:
        k = KIND.video if kind == KIND.video else KIND.photo
        if status == STATUS.PENDING:
            self.pending_n[k] += n
            self.pending_bytes[k] += size
        else:
            self.queued_n[k] += n
            self.queued_bytes[k] += size

    def merge(self, other: "Work") -> None:
        for k in (0, 1):
            self.pending_n[k] += other.pending_n[k]
            self.pending_bytes[k] += other.pending_bytes[k]
            self.queued_n[k] += other.queued_n[k]
            self.queued_bytes[k] += other.queued_bytes[k]

    @property
    def left_n(self) -> int:
        return sum(self.pending_n) + sum(self.queued_n)

    @property
    def left_bytes(self) -> int:
        return sum(self.pending_bytes) + sum(self.queued_bytes)


@dataclass
class Estimate:
    state: str = ESTIMATING  #: ``ready``, ``estimating`` (not enough data; ``wall_s`` is a rough figure) or ``nothing_left``
    now: int = 0
    wall_s: Optional[float] = None
    finish_t: Optional[int] = None  #: for the heartbeat; ``None`` when there is nothing to finish or no figure
    range_s: Optional[Tuple[float, float]] = None  #: (faster, slower) wall-clock seconds
    active_s: Optional[float] = None
    api_limited: bool = False
    history_s: int = 0
    uploads_7d: int = 0
    left_n: int = 0  #: left to check
    left_bytes: int = 0
    expected_uploads: float = 0.0
    expected_bytes: float = 0.0
    upload_share: Optional[float] = None  #: share of newly checked files that needed uploading
    speed_bps: Optional[float] = None  #: bytes uploaded per running second, last 7 days
    files_per_hour: Optional[float] = None
    duty: Optional[float] = None  #: share of time running, last 14 days
    concurrency: float = 1.0
    uploaded_total: int = 0
    review_n: int = 0
    offline: List[dict] = field(default_factory=list)  #: unplugged drives: folder_id, path, left_n, left_bytes, wall_s
    per_day: List[dict] = field(default_factory=list)
    #: seconds of uploading left in each plugged-in folder that still has files (only when ``state`` is ready)
    folder_s: Dict[int, float] = field(default_factory=dict)

    @property
    def short(self) -> bool:
        """So little is left that the uploading time says more than a date: on a computer that is mostly off, a few
        files would get a date days away (decision #302)."""
        return self.state == READY and self.active_s is not None and self.active_s < SHORT_S


class Estimator:
    """The time to finish on this computer. ``estimate`` reads a few small tables and returns one
    :class:`Estimate`; nothing is stored."""

    def __init__(self, database: Database, utc_offset: Callable[[], int] = lambda: 0):
        self.db = database
        self._utc_offset = utc_offset

    # ---- reading

    def _rows(self, now: int):
        return self.db.con.execute(
            "SELECT t, kind, size, outcome, hash_ms, check_ms, upload_ms, wait_ms FROM upload_stats WHERE t >= ?",
            (now - SPEED_WINDOW_S,)).fetchall()

    def _hours(self, now: int):
        return self.db.con.execute(
            "SELECT hour, running_s, idle_s, paused_s, allowance_s, shared_s, off_s FROM activity_hours "
            "WHERE hour >= ?", (now // 3600 - RUN_WINDOW_S // 3600,)).fetchall()

    def _pending(self) -> Dict[int, Work]:
        out: Dict[int, Work] = {}
        for folder_id, kind, status, n, size in self.db.con.execute(
                "SELECT d.folder_id, f.kind, f.status, count(*), coalesce(sum(f.size), 0) FROM files f "
                "JOIN dirs d ON d.id = f.dir_id WHERE f.status <= ? GROUP BY 1, 2, 3", (STATUS.UPLOADING,)):
            out.setdefault(folder_id, Work()).add(kind, status, n, size)
        return out

    # ---- the model

    @staticmethod
    def _fits(rows, now: int):
        by_kind: Dict[int, list] = {KIND.photo: [], KIND.video: []}
        for t, kind, size, outcome, h, c, up, wait in rows:
            if outcome == UPLOADED and up is not None:
                w = 0.5 ** ((now - t) / HALF_LIFE_S)
                by_kind[KIND.video if kind == KIND.video else KIND.photo].append(
                    (float(size), (up + (wait or 0)) / 1000.0, w))
        both = fit_line(by_kind[KIND.photo] + by_kind[KIND.video])
        fits = {}
        for k, pts in by_kind.items():
            f = fit_line(pts) if len(pts) >= 3 else None
            fits[k] = f or both
        return fits, both

    @staticmethod
    def _check_seconds(rows) -> Dict[int, float]:
        sums = {KIND.photo: [0.0, 0], KIND.video: [0.0, 0]}
        for t, kind, size, outcome, h, c, up, wait in rows:
            if outcome in (UPLOADED, ON_FLICKR, OTHER_SKIP) and (h is not None or c is not None):
                s = sums[KIND.video if kind == KIND.video else KIND.photo]
                s[0] += ((h or 0) + (c or 0)) / 1000.0
                s[1] += 1
        total = sums[KIND.photo][0] + sums[KIND.video][0]
        n = sums[KIND.photo][1] + sums[KIND.video][1]
        overall = total / n if n else 0.0
        return {k: (v[0] / v[1] if v[1] >= MIN_SHARE_ROWS else overall) for k, v in sums.items()}

    @staticmethod
    def _shares(rows) -> Tuple[Dict[int, float], Optional[float]]:
        c = {KIND.photo: [0, 0], KIND.video: [0, 0]}
        for t, kind, size, outcome, h, ch, up, wait in rows:
            if outcome in (UPLOADED, ON_FLICKR, OTHER_SKIP):
                s = c[KIND.video if kind == KIND.video else KIND.photo]
                s[1] += 1
                s[0] += outcome == UPLOADED
        n = c[0][1] + c[1][1]
        overall = (c[0][0] + c[1][0]) / n if n else None
        out = {k: (v[0] / v[1] if v[1] >= MIN_SHARE_ROWS else (1.0 if overall is None else overall))
               for k, v in c.items()}
        return out, overall

    @staticmethod
    def _seconds(work: Work, fits, check_s, shares, cap_kbs: int, allowance: int, conc: float):
        """``(active seconds, expected uploads, expected bytes, api_limited)`` for some work. Files already
        checked and waiting upload in full; files not yet checked upload at the recent share."""
        total = up_n = up_bytes = 0.0
        for k in (KIND.photo, KIND.video):
            n = work.queued_n[k] + work.pending_n[k] * shares[k]
            b = work.queued_bytes[k] + work.pending_bytes[k] * shares[k]
            up_n += n
            up_bytes += b
            if fits[k] is not None:
                total += fits[k].seconds(n, b)
            total += work.pending_n[k] * check_s[k]
        active = total / max(1.0, conc)
        if cap_kbs and cap_kbs > 0:
            active = max(active, up_bytes / (cap_kbs * 1024.0))
        limited = False
        if allowance and allowance > 0:
            floor = up_n * CALLS_PER_UPLOAD / allowance * 3600.0
            if floor > active:
                active, limited = floor, True
        return active, up_n, up_bytes, limited

    # ---- the answer

    def estimate(self, now: int, online_folders: Collection[int], *, cap_kbs: int = 0,
                 allowance_per_hour: int = 0) -> Estimate:
        """``online_folders`` are the folder IDs whose drive is plugged in now."""
        now = int(now)
        rows, hours = self._rows(now), self._hours(now)
        pending = self._pending()
        est = Estimate(now=now)
        online = Work()
        for fid, w in pending.items():
            if fid in online_folders:
                online.merge(w)
        est.left_n, est.left_bytes = online.left_n, online.left_bytes
        for status, n in self.db.con.execute("SELECT status, sum(n) FROM totals GROUP BY status"):
            if status == STATUS.REVIEW:
                est.review_n = n
            elif status == STATUS.UPLOADED:
                est.uploaded_total = n
        starts = [r[0] for r in rows] + [h[0] * 3600 for h in hours]
        est.history_s = int(min(RUN_WINDOW_S, now - min(starts))) if starts else 0
        est.uploads_7d = sum(1 for r in rows if r[3] == UPLOADED)

        run_s = sum(h[1] for h in hours)
        denom = run_s + sum(h[3] + h[5] + h[6] for h in hours)  # running + paused + shared + off
        est.duty = run_s / denom if denom > 0 else None
        run7 = sum(h[1] for h in hours if h[0] >= (now - SPEED_WINDOW_S) // 3600)
        per_file_s = sum(((r[4] or 0) + (r[5] or 0) + (r[6] or 0) + (r[7] or 0)) / 1000.0 for r in rows)
        conc = min(float(MAX_CONCURRENCY), max(1.0, per_file_s / run7)) if run7 > 0 else 1.0
        est.concurrency = conc
        if run7 > 0:
            est.speed_bps = sum(r[2] for r in rows if r[3] == UPLOADED) / run7
            est.files_per_hour = est.uploads_7d / (run7 / 3600.0)
        fits, both = self._fits(rows, now)
        check_s = self._check_seconds(rows)
        shares, est.upload_share = self._shares(rows)
        duty = est.duty if est.duty else 1.0
        self._per_day(est, now)

        for fid, w in pending.items():  # drives that aren't plugged in
            if fid in online_folders or not w.left_n:
                continue
            active = self._seconds(w, fits, check_s, shares, cap_kbs, allowance_per_hour, conc)[0]
            path = self.db.con.execute("SELECT path FROM folders WHERE id = ?", (fid,)).fetchone()
            est.offline.append({"folder_id": fid, "path": path[0] if path else "", "left_n": w.left_n,
                                "left_bytes": w.left_bytes, "wall_s": active / duty if both else None})
        if online.left_n == 0:
            est.state = NOTHING_LEFT
            return est
        active, est.expected_uploads, est.expected_bytes, est.api_limited = self._seconds(
            online, fits, check_s, shares, cap_kbs, allowance_per_hour, conc)
        if both is None:  # not one upload to learn from
            return est
        est.active_s, est.wall_s = active, active / duty
        est.finish_t = int(now + est.wall_s)
        if est.uploads_7d >= MIN_UPLOADS and run_s >= MIN_RUNNING_S:
            est.state = READY
            est.range_s = self._range(rows, hours, est.wall_s)
            for fid, w in pending.items():  # each folder's own work, as if it were uploaded alone (decision #192)
                if fid in online_folders and w.left_n:
                    est.folder_s[fid] = self._seconds(w, fits, check_s, shares, cap_kbs, allowance_per_hour,
                                                      conc)[0] / duty
        return est

    @staticmethod
    def _range(rows, hours, wall_s: float) -> Optional[Tuple[float, float]]:
        """(faster, slower): the estimate at the 75th and 25th percentile of hourly throughput."""
        run_by_hour = {h[0]: h[1] for h in hours if h[1] >= ACTIVE_HOUR_S}
        got: Dict[int, int] = {}
        for t, kind, size, outcome, *_ in rows:
            if outcome == UPLOADED and t // 3600 in run_by_hour:
                got[t // 3600] = got.get(t // 3600, 0) + size
        rates = [got.get(h, 0) / run_by_hour[h] for h in run_by_hour]
        if len(rates) < MIN_ACTIVE_HOURS:
            return None
        p25, p50, p75 = (percentile(rates, q) for q in (0.25, 0.5, 0.75))
        if p25 <= 0 or p50 <= 0 or p75 <= 0:
            return None
        return wall_s * p50 / p75, wall_s * p50 / p25

    def _per_day(self, est: Estimate, now: int) -> None:
        """The last 5 days with uploads, oldest first, from the daily totals and the raw rows."""
        off = int(self._utc_offset())
        today = (now + off) // DAY_S
        days: Dict[int, dict] = {}
        for day, n, b in self.db.con.execute(
                "SELECT day, sum(uploaded), sum(bytes) FROM upload_days GROUP BY day HAVING sum(uploaded) > 0 "
                "ORDER BY day DESC LIMIT ?", (PER_DAY,)):
            days[day] = {"day": day, "uploaded": n, "bytes": b, "first_t": None}
        for day, n, b, first in self.db.con.execute(
                "SELECT (t + ?) / 86400, count(*), sum(size), min(t) FROM upload_stats WHERE outcome = ? "
                "GROUP BY 1 ORDER BY 1 DESC LIMIT ?", (off, UPLOADED, PER_DAY)):
            d = days.setdefault(day, {"day": day, "uploaded": 0, "bytes": 0, "first_t": None})
            d["uploaded"] += n
            d["bytes"] += b
            d["first_t"] = first
        for day in sorted(days)[-PER_DAY:]:
            lo, hi = (day * DAY_S - off) // 3600, ((day + 1) * DAY_S - off) // 3600
            paused = self.db.con.execute(
                "SELECT coalesce(sum(paused_s), 0) FROM activity_hours WHERE hour >= ? AND hour < ?",
                (lo, hi)).fetchone()[0]
            d = days[day]
            d.update(paused_s=paused, so_far=(day == today))
            est.per_day.append(d)
