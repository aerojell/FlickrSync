"""flickrsync.engine: when each job runs, pausing, failures, the threads, and hashing files in Review."""
import hashlib
import os
import threading
import time
import unittest
from types import SimpleNamespace

import support  # noqa: F401
from flickrsync import db as D
from flickrsync import engine as E
from flickrsync.engine import AGAIN, Engine, Job
from test_matcher import NOW, Base as MatcherBase, photo

LEVEL = D.LEVEL


class Clock:
    def __init__(self, t=1000):
        self.t = t

    def __call__(self):
        return self.t


class SchedBase(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.events = []
        self.engine = Engine(clock=self.clock, on_event=lambda t, lvl, text: self.events.append((t, lvl, text)),
                             workers=0)
        self.runs = []

    def job(self, name="a", group="watcher", every=100, result=None, **kw):
        def run(now):
            self.runs.append((name, now))
            if isinstance(result, BaseException):
                raise result
            return result
        return self.engine.add(group, Job(name, run, every, **kw))


class Scheduling(SchedBase):
    def test_a_job_runs_at_once_and_then_every_interval(self):
        self.job("a", every=100)
        self.assertEqual(self.engine.tick("watcher"), ["a"])
        self.clock.t += 99
        self.assertEqual(self.engine.tick("watcher"), [])
        self.clock.t += 1
        self.assertEqual(self.engine.tick("watcher"), ["a"])
        self.assertEqual([t for _, t in self.runs], [1000, 1100])

    def test_first_in_delays_the_first_run(self):
        self.job("a", first_in=30)
        self.assertEqual(self.engine.tick("watcher"), [])
        self.clock.t += 30
        self.assertEqual(self.engine.tick("watcher"), ["a"])

    def test_the_interval_can_come_from_a_setting(self):
        seconds = [50]
        self.job("a", every=lambda: seconds[0])
        self.engine.tick("watcher")
        seconds[0] = 500
        self.clock.t += 50
        self.engine.tick("watcher")  # runs, and is now scheduled with the new interval
        self.clock.t += 400
        self.assertEqual(self.engine.tick("watcher"), [])
        self.clock.t += 100
        self.assertEqual(self.engine.tick("watcher"), ["a"])

    def test_groups_are_separate(self):
        self.job("a", "watcher")
        self.job("b", "catalog")
        self.assertEqual(self.engine.tick("catalog"), ["b"])
        self.assertEqual(self.engine.tick("watcher"), ["a"])

    def test_a_job_whose_gate_says_no_waits_and_is_asked_again(self):
        ready = [False]
        self.job("a", every=1000, ready=lambda: ready[0])
        self.assertEqual(self.engine.tick("watcher"), [])
        ready[0] = True
        self.clock.t += E.NOT_READY_S - 1
        self.assertEqual(self.engine.tick("watcher"), [])
        self.clock.t += 1
        self.assertEqual(self.engine.tick("watcher"), ["a"])

    def test_a_gate_that_raises_is_a_failure_not_a_quiet_no(self):
        def boom():
            raise RuntimeError("x")
        job = self.job("a", ready=boom)
        self.assertEqual(self.engine.tick("watcher"), [])  # it didn't run
        self.assertEqual(job.failures, 1)
        self.assertEqual(self.events, [(1000, LEVEL.WARNING, "a failed: RuntimeError: x")])
        self.assertEqual(job.next_t, 1000 + E.BACKOFF_FIRST_S)

    def test_a_job_that_takes_a_while_is_scheduled_from_when_it_finished(self):
        def slow(now):
            self.clock.t += 300
        self.engine.add("watcher", Job("slow", slow, 60))
        self.job("b", every=10)
        self.engine.tick("watcher")
        slow_job, b = self.engine.jobs("watcher")
        self.assertEqual(slow_job.next_t, 1300 + 60)
        self.assertEqual(self.runs, [("b", 1300)])  # the next job saw the later time
        self.assertEqual(b.next_t, 1310)

    def test_clearing_a_pause_wakes_every_thread(self):
        before = {g: self.engine._bells[g].generation() for g in (*E.GROUPS, "workers")}
        self.engine.set_pause("user", "Paused by you")
        self.engine.set_pause("user", None)
        for g, n in before.items():
            self.assertGreaterEqual(self.engine._bells[g].generation(), n + 2, g)

    def test_a_short_interval_is_asked_again_no_later_than_it(self):
        ready = [False]
        self.job("a", every=5, ready=lambda: ready[0])
        self.engine.tick("watcher")
        ready[0] = True
        self.clock.t += 5
        self.assertEqual(self.engine.tick("watcher"), ["a"])

    def test_a_pausable_job_waits_while_uploads_are_paused(self):
        self.job("claim", "uploader", every=10, pausable=True)
        self.job("match", "uploader", every=10)
        self.engine.set_pause("login", "Flickr rejected the login")
        self.assertEqual(self.engine.tick("uploader"), ["match"])
        self.engine.set_pause("login", None)
        self.clock.t += E.NOT_READY_S
        self.assertEqual(self.engine.tick("uploader"), ["claim", "match"])

    def test_again_runs_the_job_on_the_next_tick(self):
        answers = [AGAIN, AGAIN, None]
        self.engine.add("uploader", Job("match", lambda now: answers.pop(0), 600))
        n = 0
        while self.engine.tick("uploader"):
            n += 1
        self.assertEqual(n, 3)
        self.assertEqual(self.engine.next_due("uploader"), E.MAX_SLEEP_S)  # 600 s away, capped

    def test_next_due(self):
        self.assertEqual(self.engine.next_due("watcher"), E.MAX_SLEEP_S)  # no jobs
        self.job("a", every=20)
        self.assertEqual(self.engine.next_due("watcher"), 0)  # never run
        self.engine.tick("watcher")
        self.assertEqual(self.engine.next_due("watcher"), 20)
        self.clock.t += 5
        self.assertEqual(self.engine.next_due("watcher"), 15)

    def test_make_due_runs_a_job_at_the_next_chance(self):
        self.job("a", every=1000)
        self.engine.tick("watcher")
        self.assertTrue(self.engine.make_due("a"))
        self.assertFalse(self.engine.make_due("nope"))
        self.assertEqual(self.engine.tick("watcher"), ["a"])

    def test_names_and_groups_are_checked(self):
        self.job("a")
        with self.assertRaises(ValueError):
            self.job("a", "catalog")
        with self.assertRaises(ValueError):
            self.job("b", "nonsense")
        with self.assertRaises(ValueError):
            Engine(workers=5)

    def test_one_failing_job_doesnt_stop_the_others(self):
        self.job("bad", result=OSError("disk gone"))
        self.job("good")
        self.assertEqual(self.engine.tick("watcher"), ["bad", "good"])


class Failures(SchedBase):
    def test_a_failure_backs_off_and_is_reported(self):
        self.job("bad", every=10, result=OSError("disk gone"))
        self.engine.tick("watcher")
        self.assertEqual(self.events, [(1000, LEVEL.WARNING, "bad failed: OSError: disk gone")])
        self.clock.t += E.BACKOFF_FIRST_S - 1
        self.assertEqual(self.engine.tick("watcher"), [])
        self.clock.t += 1
        self.assertEqual(self.engine.tick("watcher"), ["bad"])
        self.clock.t += 2 * E.BACKOFF_FIRST_S  # the second back-off is twice as long
        self.assertEqual(self.engine.tick("watcher"), ["bad"])

    def test_three_failures_in_a_row_make_a_problem_once(self):
        bad = self.job("bad", every=10, result=OSError("disk gone"))
        for _ in range(4):
            self.engine.tick("watcher")
            self.clock.t += E.BACKOFF_LAST_S
        self.assertEqual(self.engine.problems(), {"bad": "OSError: disk gone"})
        errors = [e for e in self.events if e[1] == LEVEL.ERROR]
        self.assertEqual(len(errors), 1)
        self.assertIn("3 times", errors[0][2])
        self.assertEqual(bad.failures, 4)

    def test_a_success_clears_the_problem(self):
        answers = [OSError("x")] * 3 + [None]

        def run(now):
            a = answers.pop(0)
            if a:
                raise a
        job = self.engine.add("watcher", Job("flaky", run, 10))
        for _ in range(3):
            self.engine.tick("watcher")
            self.clock.t += E.BACKOFF_LAST_S
        self.assertIn("flaky", self.engine.problems())
        self.engine.tick("watcher")
        self.assertEqual(self.engine.problems(), {})
        self.assertEqual(job.failures, 0)

    def test_the_back_off_has_a_ceiling(self):
        job = self.job("bad", every=10, result=OSError("x"))
        for _ in range(12):
            self.engine.tick("watcher")
            self.clock.t = job.next_t
        self.assertEqual(job.next_t - self.clock.t, 0)
        self.engine.tick("watcher")
        self.assertEqual(job.next_t - self.clock.t, E.BACKOFF_LAST_S)

    def test_retry_now_forgets_the_problem_so_it_can_be_reported_again(self):
        bad = self.job("bad", every=10, result=OSError("x"))
        for _ in range(3):
            self.engine.tick("watcher")
            self.clock.t = bad.next_t
        self.assertIn("bad", self.engine.problems())
        self.engine.make_due("bad")
        self.assertEqual(self.engine.problems(), {})
        self.assertEqual(bad.failures, 0)
        for _ in range(3):
            self.engine.tick("watcher")
            self.clock.t = bad.next_t
        self.assertEqual(len([e for e in self.events if e[1] == LEVEL.ERROR]), 2)

    def test_a_worker_that_keeps_failing_is_logged_once_then_a_problem_once(self):
        wait = [self.engine._worker_failed(1, OSError("db"), 1000 + i) for i in range(5)]
        self.assertEqual(wait[:3], [60, 120, 240])
        self.assertEqual([e[1] for e in self.events], [LEVEL.WARNING, LEVEL.ERROR])
        self.assertEqual(self.engine.problems(), {"upload": "OSError: db"})
        self.engine._worker_failed(2, OSError("db"), 1010)  # another worker: its own count
        self.engine._worker_ok(1)
        self.assertIn("upload", self.engine.problems())  # worker 2 is still failing
        self.engine._worker_ok(2)
        self.assertEqual(self.engine.problems(), {})
        self.engine._worker_ok(2)  # harmless

    def test_a_sink_that_fails_doesnt_matter(self):
        def broken(*a):
            raise RuntimeError("nope")
        engine = Engine(clock=self.clock, on_event=broken, workers=0)
        engine.add("watcher", Job("bad", lambda now: 1 / 0, 10))
        self.assertEqual(engine.tick("watcher"), ["bad"])

    def test_events_go_to_the_activity_table(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            with D.Database(Path(tmp)) as database:
                sink = E.event_sink(database)
                sink(NOW, LEVEL.WARNING, "scan  failed:\n boom")
                row = database.con.execute("SELECT t, level, code, detail FROM events").fetchone()
        self.assertEqual(row, (NOW, LEVEL.WARNING, D.EVENT.JOB_PROBLEM, "scan failed: boom"))


class Pausing(unittest.TestCase):
    def test_the_first_reason_wins_and_all_must_clear(self):
        e = Engine(workers=0)
        self.assertIsNone(e.pause_reason())
        e.set_pause("login", "Login rejected")
        e.set_pause("user", "Paused by you")
        self.assertEqual(e.pause_reason(), "Login rejected")
        e.set_pause("login", None)
        self.assertEqual(e.pause_reason(), "Paused by you")
        e.set_pause("user", "")
        self.assertIsNone(e.pause_reason())


def result(kind, wait_s=0):
    return SimpleNamespace(kind=kind, wait_s=wait_s)


def until(test, condition, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return
        time.sleep(0.01)
    test.fail("timed out waiting")


class Threads(unittest.TestCase):
    def tearDown(self):
        engine = getattr(self, "engine", None)
        if engine is not None:
            engine.stop(5)

    def test_every_group_runs_on_its_own_thread_and_ends_cleanly(self):
        exits = []
        self.engine = Engine(on_thread_exit=lambda: exits.append(threading.current_thread().name), workers=2,
                             upload_step=lambda now: result("idle"))
        seen = {}
        for group in E.GROUPS:
            self.engine.add(group, Job(group, lambda now, g=group: seen.setdefault(g, threading.current_thread().name),
                                       0.01))
        self.engine.start()
        until(self, lambda: len(seen) == 4)
        self.assertEqual(len(set(seen.values())), 4)
        self.assertTrue(self.engine.running)
        self.assertTrue(self.engine.stop(5))
        self.assertFalse(self.engine.running)
        self.assertEqual(len(exits), 4 + 2)

    def test_start_twice_is_refused(self):
        self.engine = Engine(workers=0)
        self.engine.start()
        with self.assertRaises(RuntimeError):
            self.engine.start()

    def test_a_job_can_be_run_sooner_by_waking_its_thread(self):
        self.engine = Engine(workers=0)
        count = []
        self.engine.add("catalog", Job("refresh", lambda now: count.append(1), 3600))
        self.engine.start()
        until(self, lambda: len(count) == 1)
        time.sleep(0.1)
        self.assertEqual(len(count), 1)  # asleep until the next due time
        self.engine.make_due("refresh")
        until(self, lambda: len(count) == 2)

    def test_a_failing_job_leaves_the_thread_running(self):
        self.engine = Engine(workers=0)
        self.engine.add("shared", Job("bad", lambda now: 1 / 0, 0.01))
        ok = []
        self.engine.add("shared", Job("ok", lambda now: ok.append(1), 0.01))
        self.engine.start()
        until(self, lambda: len(ok) >= 3)
        self.assertTrue(self.engine.running)

    def test_workers_call_the_upload_step_and_go_on_after_work(self):
        answers = [result("uploaded")] * 3 + [result("idle")]
        calls = []

        def step(now):
            calls.append(now)
            return answers.pop(0) if answers else result("idle")
        self.engine = Engine(workers=1, upload_step=step)
        self.engine.start()
        until(self, lambda: len(calls) >= 4)
        time.sleep(0.1)
        self.assertEqual(len(calls), 4)  # then idle: asleep

    def test_workers_wait_while_paused_and_resume_when_it_clears(self):
        calls = []
        self.engine = Engine(workers=2, upload_step=lambda now: calls.append(now) or result("idle"))
        self.engine.set_pause("user", "Paused by you")
        self.engine.start()
        time.sleep(0.2)
        self.assertEqual(calls, [])
        self.engine.set_pause("user", None)
        until(self, lambda: len(calls) >= 1)

    def test_a_failing_upload_step_leaves_the_worker_running(self):
        events = []
        self.engine = Engine(workers=1, on_event=lambda t, lvl, text: events.append(text),
                             upload_step=lambda now: 1 / 0)
        self.engine.start()
        until(self, lambda: events)
        self.assertIn("ZeroDivisionError", events[0])
        self.assertTrue(self.engine.running)

    def test_stopping_lets_a_running_upload_finish(self):
        started, release, finished = threading.Event(), threading.Event(), threading.Event()

        def step(now):
            started.set()
            release.wait(5)
            finished.set()
            return result("uploaded")
        self.engine = Engine(workers=1, upload_step=step)
        self.engine.start()
        self.assertTrue(started.wait(5))
        ended = []
        stopper = threading.Thread(target=lambda: ended.append(self.engine.stop(5)))
        stopper.start()
        time.sleep(0.2)
        self.assertTrue(stopper.is_alive())  # waiting for the upload
        self.assertFalse(finished.is_set())
        release.set()
        stopper.join(5)
        self.assertTrue(finished.is_set())
        self.assertEqual(ended, [True])

    def test_each_thread_closes_its_own_database_connection(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            with D.Database(Path(tmp)) as database:
                database.con.execute("SELECT 1")
                used = []
                self.engine = Engine(on_thread_exit=database.close_thread, workers=1,
                                     upload_step=lambda now: used.append(database.con.execute("SELECT 1").fetchone())
                                     or result("idle"))
                for group in E.GROUPS:
                    self.engine.add(group, Job(group, lambda now: database.con.execute("SELECT 1").fetchone(), 0.01))
                self.engine.start()
                until(self, lambda: used)
                time.sleep(0.1)
                self.assertGreater(len(database._all), 1)
                self.assertTrue(self.engine.stop(5))
                self.assertEqual(len(database._all), 1)  # only this thread's is left
                database.con.execute("SELECT 1")  # and it still works


class WorkerWaits(unittest.TestCase):
    def test_how_long_a_worker_waits_after_each_answer(self):
        wait = Engine._worker_wait
        for kind in ("uploaded", "skipped", "vanished", "changed", "deferred", "problem"):
            self.assertEqual(wait(result(kind)), 0)
        self.assertEqual(wait(result("idle")), E.IDLE_WAIT_S)
        self.assertEqual(wait(result("limited")), E.LIMITED_WAIT_S)
        self.assertEqual(wait(result("retry")), E.RETRY_WAIT_S)
        self.assertEqual(wait(result("paused")), E.PAUSED_WAIT_S)
        self.assertEqual(wait(result("waiting", 20)), 20)
        self.assertEqual(wait(result("waiting", 5000)), E.WAITING_MAX_S)
        self.assertEqual(wait(result("waiting", 0)), 1)


class HashReview(MatcherBase):
    def put_in_review(self, *names):
        self.scan()
        with self.db.transaction() as con:
            con.execute(f"UPDATE files SET status = ? WHERE name IN ({','.join('?' * len(names))})",
                        (D.STATUS.REVIEW, *names))

    def sha1(self, name):
        return self.con.execute("SELECT sha1 FROM files WHERE name = ?", (name,)).fetchone()[0]

    def test_files_in_review_get_their_fingerprint(self):
        a = self.make("a.jpg", photo())
        self.make("b.jpg", photo(scan=b"\x01" * 64))
        self.put_in_review("a.jpg", "b.jpg")
        self.assertEqual(E.hash_review(self.db, NOW), 2)
        self.assertEqual(self.sha1("a.jpg"), hashlib.sha1(a.read_bytes()).digest())
        self.assertNotEqual(self.sha1("a.jpg"), self.sha1("b.jpg"))
        self.assertEqual(E.hash_review(self.db, NOW), 0)  # nothing left

    def test_only_files_in_review_are_hashed(self):
        self.make("a.jpg", photo())
        self.scan()
        self.assertEqual(E.hash_review(self.db, NOW), 0)
        self.assertIsNone(self.sha1("a.jpg"))

    def test_a_batch_has_a_limit(self):
        for i in range(5):
            self.make(f"{i}.jpg", photo(scan=bytes([i]) * 64))
        self.put_in_review(*(f"{i}.jpg" for i in range(5)))
        self.assertEqual(E.hash_review(self.db, NOW, limit=2), 2)
        self.assertEqual(E.hash_review(self.db, NOW, limit=2), 2)
        self.assertEqual(E.hash_review(self.db, NOW, limit=2), 1)

    def test_a_changed_or_missing_file_is_left_alone_and_doesnt_block_the_rest(self):
        a = self.make("a.jpg", photo())
        b = self.make("b.jpg", photo(scan=b"\x01" * 64))
        self.make("c.jpg", photo(scan=b"\x02" * 64))
        self.put_in_review("a.jpg", "b.jpg", "c.jpg")
        a.write_bytes(a.read_bytes() + b"more")  # changed since it was indexed
        os.remove(b)
        self.assertEqual(E.hash_review(self.db, NOW, limit=1), 1)
        self.assertIsNone(self.sha1("a.jpg"))
        self.assertIsNone(self.sha1("b.jpg"))
        self.assertIsNotNone(self.sha1("c.jpg"))

    def test_a_folder_that_isnt_allowed_now_is_left_alone(self):
        self.make("a.jpg", photo())
        self.put_in_review("a.jpg")
        asked = []
        self.assertEqual(E.hash_review(self.db, NOW, allowed=lambda root: asked.append(root) or False), 0)
        self.assertEqual(asked, [str(self.root)])
        self.assertIsNone(self.sha1("a.jpg"))
        self.assertEqual(E.hash_review(self.db, NOW, allowed=lambda root: True), 1)

    def test_a_file_that_left_review_while_being_hashed_isnt_counted(self):
        self.make("a.jpg", photo())
        self.put_in_review("a.jpg")

        def hasher(path, stop):
            with self.db.transaction() as con:
                con.execute("UPDATE files SET status = ?", (D.STATUS.SKIPPED,))
            return b"" * 20
        self.assertEqual(E.hash_review(self.db, NOW, hasher=hasher), 0)
        self.assertIsNone(self.sha1("a.jpg"))

    def test_it_stops_when_asked(self):
        self.make("a.jpg", photo())
        self.put_in_review("a.jpg")
        self.assertEqual(E.hash_review(self.db, NOW, stop=lambda: True), 0)
        self.assertIsNone(self.sha1("a.jpg"))
        # a hasher that gives up part-way leaves the file for next time
        self.assertEqual(E.hash_review(self.db, NOW, hasher=lambda path, stop: None), 0)
        self.assertIsNone(self.sha1("a.jpg"))


if __name__ == "__main__":
    unittest.main()
