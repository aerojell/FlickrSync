"""The engine's threads and their scheduling (PLAN.md -> *Resource use* -> *Engine scheduling*, decision #74).

This module only decides *when* the other modules' methods run. It never calls Flickr and never
touches photo files itself, apart from :func:`hash_review`, which reads files to fingerprint them.

* Four groups of work, each run by one thread: ``watcher`` (drive scans), ``catalog`` (library
  refresh, snapshots, other apps), ``shared`` (heartbeat, other computers' files) and ``uploader``
  (matching, claiming, recovery). Up to four upload workers run beside them and call the upload
  step; the real limit on how many upload at once is :class:`flickrsync.parallel.Parallelism`.
* Each thread is one loop: run the jobs that are due, then sleep until the next one is due or until
  it is woken (a drive change, a new setting, stop). There is no scheduler class beyond that.
* A job that raises is logged and tried again after a back-off; it never ends its thread. Three
  failures in a row make it a Problem.
* One :meth:`Engine.pause_reason` says why uploads are stopped, for the workers and the dashboard.
* The clock is injected and :meth:`Engine.tick` runs the due jobs once, so tests are deterministic.
* A **heavy** job (full rescan, weekly re-read, snapshot building, hashing, HEIC conversion) is held while the
  computer is on battery, unless it has been waiting longer than its ``overdue_s`` (decision #77).
* **Memory watch (decision #78).** With a :class:`MemoryWatch` the engine runs a ``memory`` job every minute. When
  memory has stayed too high for too long it pauses new uploads, waits for the running ones to finish (at most
  ``RESTART_WAIT_S``), then sets :attr:`Engine.restart_ready` and calls ``on_restart``. It never stops or
  re-launches the process itself; whoever owns the process does that (``__main__``, step 8/9).
* After sleep or a long gap the jobs that became due start a few seconds apart, not all at once; if the
  clock goes back, no job waits longer than its own interval (decision #77).
"""
from __future__ import annotations

import os
import sys
import threading
import time
import traceback
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple, Union

from cedarwoodcommon import power as _power
from flickrsync import log as _log
from flickrsync.db import EVENT, LEVEL, STATUS, Database
from flickrsync.memwatch import MemoryWatch

log = _log.get("engine")

GROUPS = ("watcher", "catalog", "shared", "uploader")
MAX_WORKERS = 4
MAX_SLEEP_S = 60.0  #: a thread wakes at least this often
NOT_READY_S = 30  #: how long to wait before asking a job's gate again
BACKOFF_FIRST_S = 60
BACKOFF_LAST_S = 3600
PROBLEM_AFTER = 3  #: failures in a row that become a Problem
PAUSED_WAIT_S = 15
IDLE_WAIT_S = 30
LIMITED_WAIT_S = 5
RETRY_WAIT_S = 5
WAITING_MAX_S = 60
JOIN_S = 60.0
EXAMINE_MAX = 1000  #: most files looked at in one hashing pass
WAKE_GAP_S = 120  #: a longer gap between two ticks of a group means sleep or a clock change
STAGGER_S = 5  #: jobs that became due during a gap start this far apart
GROUP_OFFSET_S = 2  #: and each group starts a little after the one before
HEAVY_OVERDUE_S = 6 * 3600  #: a heavy job held for this long on battery runs anyway
MEMORY_EVERY_S = 60  #: how often memory use is read
RESTART_WAIT_S = 30 * 60  #: a restart waits this long for running uploads to finish, then goes ahead

#: A job returns this when there is more to do right away (it still yields to the other jobs).
AGAIN = object()

#: What ``upload_next`` can answer, grouped by how the worker should go on.
_BUSY = {"uploaded", "skipped", "vanished", "changed", "deferred", "problem"}


@dataclass
class Job:
    """One piece of scheduled work. ``run(now)`` gets the time in whole seconds."""
    name: str
    run: Callable[[int], object]
    every: Union[float, Callable[[], float]]  #: seconds between runs (a function if a setting decides)
    ready: Optional[Callable[[], bool]] = None  #: skipped while this says no (the library isn't read yet)
    pausable: bool = False  #: skipped while uploads are paused
    first_in: float = 0.0  #: seconds after start before the first run
    heavy: bool = False  #: held while on battery (see :meth:`Engine.heavy_ok`)
    overdue_s: float = HEAVY_OVERDUE_S  #: ... unless it has been held this long
    # kept by the engine
    next_t: Optional[float] = field(default=None, repr=False)
    failures: int = field(default=0, repr=False)
    last_error: str = field(default="", repr=False)
    held_since: Optional[float] = field(default=None, repr=False)  #: when a heavy job was first held back
    running: Optional[Tuple[float, int]] = field(default=None, repr=False)  #: while it runs: (when on the monotonic clock, thread id), one value so a reader never sees half

    def interval(self) -> float:
        return float(self.every() if callable(self.every) else self.every)


class _Bell:
    """Wakes sleeping threads. A ring that comes before the wait isn't lost."""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._gen = 0

    def generation(self) -> int:
        with self._cond:
            return self._gen

    def ring(self) -> None:
        with self._cond:
            self._gen += 1
            self._cond.notify_all()

    def wait(self, seen: int, timeout: float) -> None:
        with self._cond:
            if self._gen == seen and timeout > 0:
                self._cond.wait(timeout)


Sink = Callable[[int, int, str], None]  # (time, level, text)


def event_sink(database: Database) -> Sink:
    """An event sink that writes to the Activity table (``events``)."""
    def write(now: int, level: int, text: str) -> None:
        with database.transaction() as con:
            con.execute("INSERT INTO events (t, level, code, file_id, detail) VALUES (?,?,?,?,?)",
                        (now, level, EVENT.JOB_PROBLEM, None, " ".join(text.split())[:200]))
    return write


class Engine:
    def __init__(self, *, clock: Callable[[], float] = time.time, on_event: Optional[Sink] = None,
                 on_thread_exit: Optional[Callable[[], None]] = None, workers: int = MAX_WORKERS,
                 upload_step: Optional[Callable[[int], object]] = None,
                 on_power: Callable[[], bool] = _power.on_power, memory: Optional[MemoryWatch] = None,
                 on_restart: Optional[Callable[[], None]] = None):
        if not 0 <= workers <= MAX_WORKERS:
            raise ValueError("workers must be 0 to 4")
        self._clock = clock
        self._on_event = on_event
        self._on_thread_exit = on_thread_exit
        self._n_workers = workers
        self._upload_step = upload_step
        self._on_power = on_power
        self._jobs: Dict[str, List[Job]] = {g: [] for g in GROUPS}
        self._bells: Dict[str, _Bell] = {g: _Bell() for g in GROUPS}
        self._bells["workers"] = _Bell()
        self._pauses: Dict[str, str] = {}
        self._worker_failures: Dict[int, int] = {}  # worker number -> failures in a row
        self._problems: Dict[str, str] = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._threads: List[threading.Thread] = []
        self._started = 0.0
        self._last_tick: Dict[str, float] = {}  #: when each group's last tick ended
        self._memory = memory
        self._on_restart = on_restart
        self._busy = 0  #: upload workers inside the upload step right now
        self._restart_asked: Optional[int] = None  #: when a memory restart was asked for
        #: Set when it is safe to stop and re-launch: memory stayed too high and no upload is running.
        self.restart_ready = threading.Event()
        self.watchdog: Optional[Callable[[int], None]] = None  #: run every ``watchdog_every`` seconds on a thread of its own (decision #243)
        self.watchdog_every = 60.0
        if memory is not None:
            self.add("shared", Job("memory", self._memory_step, MEMORY_EVERY_S))

    # ----------------------------------------------------------------- set-up

    def add(self, group: str, job: Job) -> Job:
        if group not in self._jobs:
            raise ValueError(f"unknown group {group!r}")
        if any(j.name == job.name for gs in self._jobs.values() for j in gs):
            raise ValueError(f"duplicate job {job.name!r}")
        self._jobs[group].append(job)
        return job

    def jobs(self, group: Optional[str] = None) -> List[Job]:
        if group is not None:
            return list(self._jobs[group])
        return [j for g in GROUPS for j in self._jobs[g]]

    # ----------------------------------------------------------------- pausing

    def set_pause(self, key: str, reason: Optional[str]) -> None:
        """Pause uploads for ``key`` with a reason shown to the user, or clear it with ``None``."""
        with self._lock:
            if reason:
                self._pauses[key] = reason
            else:
                self._pauses.pop(key, None)
        self.wake()  # the workers, and the jobs that were held back

    def pause_reason(self) -> Optional[str]:
        """Why uploads are paused, or ``None``. The first reason set wins; a running upload finishes. A different
        Flickr account is told in place of "Setup isn't finished", which it can be the cause of."""
        with self._lock:
            for key, reason in self._pauses.items():
                return self._pauses.get("account", reason) if key == "setup" else reason
            return None

    def problems(self) -> Dict[str, str]:
        """Jobs that failed three times in a row, with the last error (name -> text)."""
        with self._lock:
            return dict(self._problems)

    @property
    def stopping(self) -> bool:
        return self._stop.is_set()

    def sleep(self, seconds: float) -> bool:
        """Wait up to ``seconds``, or until the engine is asked to stop. Returns True if it is stopping."""
        return self._stop.wait(seconds)

    # ----------------------------------------------------------------- memory watch

    def busy_workers(self) -> int:
        with self._lock:
            return self._busy

    def _memory_step(self, now: int) -> None:
        watch = self._memory
        assert watch is not None
        if self._restart_asked is None:
            if watch.sample(now):
                self._restart_asked = now
                self.set_pause("restart", "Restarting to free memory")
                used = (watch.last_bytes or 0) // (1024 * 1024)
                log.warning("memory stayed above %d MB (now %d MB); restarting when uploads are idle",
                            watch.limit // (1024 * 1024), used)
                self._emit(now, LEVEL.WARNING, f"memory is {used} MB; restarting when idle")
        if self._restart_asked is not None and not self.restart_ready.is_set():
            if self.busy_workers() == 0 or now - self._restart_asked >= RESTART_WAIT_S:
                watch.record_restart(now)
                self._emit(now, LEVEL.INFO, "restarting to free memory")
                self.restart_ready.set()
                if self._on_restart is not None:
                    self._on_restart()
        text = watch.problem(now)
        with self._lock:
            if text:
                self._problems["memory"] = text
            else:
                self._problems.pop("memory", None)

    # ----------------------------------------------------------------- scheduling

    def _now(self) -> int:
        return int(self._clock())

    def heavy_ok(self, since: Optional[float] = None, overdue_s: float = HEAVY_OVERDUE_S, now: Optional[int] = None
                 ) -> bool:
        """May heavy work start? Yes on power (or when the state can't be read). On battery only if it has been
        waiting since ``since`` for longer than ``overdue_s``. One gate for every heavy job, and for HEIC
        conversion, which asks without a job (decision #77)."""
        if self._on_power():
            return True
        t = self._now() if now is None else now
        return since is not None and t - since >= overdue_s

    def held_on_battery(self, name: str) -> bool:
        """Is this heavy job waiting for mains power now? For the status bar."""
        return any(job.held_since is not None and not self.heavy_ok(job.held_since, job.overdue_s)
                   for jobs in self._jobs.values() for job in jobs if job.name == name)

    def _blocked(self, job: Job, t: Optional[float] = None) -> bool:
        if job.pausable and self.pause_reason():
            return True
        if job.ready is not None and not job.ready():
            return True
        if job.heavy:
            if self.heavy_ok(job.held_since, job.overdue_s, t):
                return False
            if job.held_since is None:
                # Held since it was due; a job made due by ``make_due`` (next_t 0) is held since now.
                job.held_since = job.next_t if job.next_t else (t if t is not None else self._now())
            return True
        return False

    def tick(self, group: str, now: Optional[int] = None) -> List[str]:
        """Run each job of ``group`` that is due, once, in order. Returns the names that ran."""
        ran: List[str] = []
        self._after_gap(group, self._now() if now is None else now)
        try:
            self._tick_jobs(group, now, ran)
        finally:
            self._last_tick[group] = self._now() if now is None else now
        return ran

    def _after_gap(self, group: str, t: float) -> None:
        """Sleep, hibernation or a clock change since this group last ticked: spread the jobs that are due
        so they don't all start together, and never leave one waiting for longer than its interval."""
        last = self._last_tick.get(group)
        if last is None:
            return
        jobs = self._jobs[group]
        if t < last:
            for job in jobs:
                if job.next_t is not None and job.next_t > t + job.interval():
                    job.next_t = t + job.interval()
            log.info("clock went back by %d s; %s jobs rescheduled", int(last - t), group)
        elif t - last > WAKE_GAP_S:
            due = [j for j in jobs if j.next_t is not None and j.next_t <= t]
            base = GROUPS.index(group) * GROUP_OFFSET_S
            for i, job in enumerate(due):
                job.next_t = t + base + i * STAGGER_S
            if due:
                log.info("after a gap of %d s, %d %s jobs start staggered", int(t - last), len(due), group)

    def _tick_jobs(self, group: str, now: Optional[int], ran: List[str]) -> None:
        for job in self._jobs[group]:
            if self.stopping:
                break
            t = self._now() if now is None else now  # read again after each job: one may take minutes
            if job.next_t is None:
                job.next_t = t + job.first_in
            if job.next_t > t:
                continue
            try:
                blocked = self._blocked(job, t)
            except Exception as exc:  # a broken gate is a failure, not a quiet "no"
                self._failed(job, exc, t)
                continue
            if blocked:
                job.next_t = t + min(NOT_READY_S, max(1.0, job.interval()))
                continue
            job.held_since = None
            ran.append(job.name)
            job.running = (time.monotonic(), threading.get_ident())
            try:
                result = job.run(t)
            except Exception as exc:  # a job must never end its thread
                self._failed(job, exc, self._now() if now is None else now)
                continue
            finally:
                job.running = None
            self._succeeded(job)
            end = self._now() if now is None else now  # the interval counts from when the job finished
            job.next_t = end if result is AGAIN else end + job.interval()

    def running_jobs(self, longer_than: float = 0.0) -> List[Tuple[Job, float]]:
        """The jobs running now that have run for more than ``longer_than`` seconds, with how long. A job stuck in a
        call to the system shows here, and nowhere else (the thread of its group does no other work meanwhile)."""
        now = time.monotonic()
        out = []
        for jobs in self._jobs.values():
            for job in jobs:
                running = job.running
                if running is not None and now - running[0] > longer_than:
                    out.append((job, now - running[0]))
        return out

    @staticmethod
    def where(job: Job, depth: int = 6) -> str:
        """The last few calls of the thread that is running ``job``, for the log (file names and lines of the code only)."""
        running = job.running
        frame = sys._current_frames().get(running[1]) if running is not None else None
        if frame is None:
            return "not running"
        return " < ".join(f"{os.path.basename(f.filename)}:{f.lineno} {f.name}"
                          for f in reversed(traceback.extract_stack(frame)[-depth:]))

    def next_due(self, group: str, now: Optional[int] = None) -> float:
        """Seconds until a job of ``group`` is next due (0 if one is due now); ``MAX_SLEEP_S`` if none."""
        t = self._now() if now is None else now
        due = [(j.next_t if j.next_t is not None else t + j.first_in) - t for j in self._jobs[group]]
        return max(0.0, min(due + [MAX_SLEEP_S]))

    def _emit(self, now: int, level: int, text: str) -> None:
        if self._on_event is None:
            return
        try:
            self._on_event(now, level, text)
        except Exception:
            pass  # reporting must never break the thread that reports

    def _failed(self, job: Job, exc: BaseException, now: int) -> None:
        job.failures += 1
        job.last_error = f"{type(exc).__name__}: {exc}"[:200]
        job.next_t = now + min(BACKOFF_LAST_S, BACKOFF_FIRST_S * 2 ** (job.failures - 1))
        log.warning("job %s failed (%d in a row): %s", job.name, job.failures, job.last_error)
        log.debug("job %s next try at %s", job.name, job.next_t)
        if job.failures >= PROBLEM_AFTER:
            with self._lock:
                self._problems[job.name] = job.last_error
            if job.failures == PROBLEM_AFTER:
                self._emit(now, LEVEL.ERROR, f"{job.name} failed {job.failures} times: {job.last_error}")
        else:
            self._emit(now, LEVEL.WARNING, f"{job.name} failed: {job.last_error}")

    def _succeeded(self, job: Job) -> None:
        if job.failures:
            job.failures = 0
            job.last_error = ""
            with self._lock:
                self._problems.pop(job.name, None)

    # ----------------------------------------------------------------- threads

    def wake(self, group: Optional[str] = None) -> None:
        """Wake a group's thread (or the upload workers, or all) so it looks at its jobs now."""
        for name in ([group] if group else list(self._bells)):
            self._bells[name].ring()

    def job(self, name: str) -> Optional[Job]:
        """The job called ``name``, to look at (its failures, its last error)."""
        return next((j for jobs in self._jobs.values() for j in jobs if j.name == name), None)

    def make_due(self, name: str) -> bool:
        """Run job ``name`` at the next chance, and wake its thread."""
        for group, jobs in self._jobs.items():
            for job in jobs:
                if job.name == name:
                    job.next_t = 0.0
                    self._succeeded(job)  # forgets its failures and any Problem
                    self.wake(group)
                    return True
        return False

    def _loop(self, group: str) -> None:
        bell = self._bells[group]
        try:
            while not self.stopping:
                seen = bell.generation()
                self.tick(group)
                if self.stopping:
                    break
                bell.wait(seen, min(self.next_due(group), MAX_SLEEP_S))
        finally:
            self._thread_exit()

    def _worker_failed(self, number: int, exc: BaseException, now: int) -> float:
        """Count a failure of the upload step. The first is logged, three in a row on one worker become
        a Problem (logged once); returns how long that worker waits."""
        text = f"{type(exc).__name__}: {exc}"[:200]
        with self._lock:
            n = self._worker_failures[number] = self._worker_failures.get(number, 0) + 1
            if n >= PROBLEM_AFTER:
                self._problems["upload"] = text
        if n == 1:
            self._emit(now, LEVEL.WARNING, f"upload failed: {text}")
        elif n == PROBLEM_AFTER:
            self._emit(now, LEVEL.ERROR, f"upload failed {n} times: {text}")
        return min(BACKOFF_LAST_S, BACKOFF_FIRST_S * 2 ** (n - 1))

    def _worker_ok(self, number: int) -> None:
        with self._lock:
            if self._worker_failures.pop(number, None) is not None and not self._worker_failures:
                self._problems.pop("upload", None)

    def _worker(self, number: int = 1) -> None:
        bell = self._bells["workers"]
        step = self._upload_step
        try:
            while not self.stopping and step is not None:
                seen = bell.generation()
                wait = IDLE_WAIT_S
                if self.pause_reason():
                    wait = PAUSED_WAIT_S
                else:
                    now = self._now()
                    with self._lock:
                        self._busy += 1
                    try:
                        result = step(now)
                    except Exception as exc:
                        wait = self._worker_failed(number, exc, now)
                    else:
                        self._worker_ok(number)
                        wait = self._worker_wait(result)
                    finally:
                        with self._lock:
                            self._busy -= 1
                if wait > 0 and not self.stopping:
                    bell.wait(seen, wait)
        finally:
            self._thread_exit()

    @staticmethod
    def _worker_wait(result: object) -> float:
        kind = getattr(result, "kind", "idle")
        if kind in _BUSY:
            return 0.0
        if kind in ("retry", "uncertain"):
            return RETRY_WAIT_S
        if kind == "limited":
            return LIMITED_WAIT_S
        if kind == "waiting":
            return min(WAITING_MAX_S, max(1, int(getattr(result, "wait_s", 0) or 1)))
        if kind == "paused":
            return PAUSED_WAIT_S
        return IDLE_WAIT_S

    def _thread_exit(self) -> None:
        if self._on_thread_exit is not None:
            try:
                self._on_thread_exit()
            except Exception:
                pass

    def start(self) -> None:
        if self._threads:
            raise RuntimeError("already started")
        self._stop.clear()
        self._started = self._clock()
        for group in GROUPS:
            self._spawn(f"flickrsync-{group}", self._loop, group)
        if self.watchdog is not None:
            self._spawn("flickrsync-watchdog", self._watchdog_loop)
        if self._upload_step is not None:
            for n in range(self._n_workers):
                self._spawn(f"flickrsync-upload-{n + 1}", self._worker, n + 1)

    def _watchdog_loop(self) -> None:
        """The watchdog has a thread of its own: it must run when a job of any group is stuck in a call to the system,
        and it only reads and logs."""
        while not self.sleep(self.watchdog_every):
            try:
                self.watchdog(self._now())
            except Exception as exc:  # a broken watchdog must not end its thread
                log.warning("the watchdog failed: %s", exc)

    def _spawn(self, name: str, target: Callable[..., None], *args: object) -> None:
        thread = threading.Thread(target=target, args=args, name=name, daemon=True)
        self._threads.append(thread)
        thread.start()

    @property
    def running(self) -> bool:
        return any(t.is_alive() for t in self._threads)

    def stop(self, timeout: float = JOIN_S) -> bool:
        """Stop the threads. A running upload finishes first. Returns True if every thread ended."""
        self._stop.set()
        self.wake()
        end = time.monotonic() + timeout
        for thread in self._threads:
            thread.join(max(0.0, end - time.monotonic()))
        alive = [t for t in self._threads if t.is_alive()]
        self._threads = alive
        return not alive


# ----------------------------------------------------------------------------- hashing files in Review

def hash_review(database: Database, now: int, *, limit: int = 20,
                stop: Optional[Callable[[], bool]] = None,
                allowed: Optional[Callable[[str], bool]] = None,
                hasher: Optional[Callable[..., Optional[bytes]]] = None) -> int:
    """Fingerprint files waiting in Review that have none, so a decision made on another computer can
    find them. A file that changed or went away since it was indexed is left alone. Returns how many
    were hashed; a full batch means there may be more. ``allowed(root)`` says whether a folder may be read
    now; the caller holds back removable drives so they can sleep."""
    if hasher is None:
        from flickrsync.uploader import sha1_of as hasher
    done = examined = last = 0
    while done < limit and examined < EXAMINE_MAX:
        rows = database.con.execute(
            "SELECT f.id, f.name, f.size, f.mtime, d.path, o.path FROM files f "
            "JOIN dirs d ON d.id = f.dir_id JOIN folders o ON o.id = d.folder_id "
            "WHERE f.status = ? AND f.sha1 IS NULL AND f.id > ? ORDER BY f.id LIMIT ?",
            (STATUS.REVIEW, last, limit)).fetchall()
        if not rows:
            break
        for fid, name, size, mtime, rel, root in rows:
            last = fid
            examined += 1
            if done >= limit or (stop is not None and stop()):
                return done
            if allowed is not None and not allowed(root):
                continue
            path = os.path.join(root, *rel.split("/"), name) if rel else os.path.join(root, name)
            try:
                st = os.stat(path)
                if st.st_size != size or int(st.st_mtime) != mtime:
                    continue
                digest = hasher(path, stop)
            except OSError:
                continue
            if digest is None:
                return done
            with database.transaction() as con:
                changed = con.execute("UPDATE files SET sha1 = ? WHERE id = ? AND status = ? AND sha1 IS NULL",
                                      (digest, fid, STATUS.REVIEW)).rowcount
            done += 1 if changed else 0
    return done
