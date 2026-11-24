"""Memory reading, the memory watch and the engine's restart-when-idle rule (decision #78)."""
import json
import tempfile
import threading
import unittest
from pathlib import Path

import support  # noqa: F401
from cedarwoodcommon import memory
from flickrsync import engine as E
from flickrsync import memwatch as W
from flickrsync.engine import Engine

MB = 1024 * 1024
T0 = 1_800_000_000


class Parsers(unittest.TestCase):
    def test_statm(self):
        self.assertEqual(memory.parse_statm("5000 1200 300 10 0 900 0", 4096), 1200 * 4096)
        for bad in ("", "1", "1 x"):
            self.assertIsNone(memory.parse_statm(bad, 4096))
        self.assertIsNone(memory.parse_statm("1 2", 0))

    def test_meminfo(self):
        text = "MemTotal:  16000000 kB\nMemFree:  100 kB\nMemAvailable:    8000000 kB\n"
        self.assertEqual(memory.parse_meminfo_available(text), 8_000_000 * 1024)
        self.assertIsNone(memory.parse_meminfo_available("MemTotal: 5 kB\n"))

    def test_ps(self):
        self.assertEqual(memory.parse_ps_rss(" 123456\n"), 123456 * 1024)
        self.assertIsNone(memory.parse_ps_rss("RSS\n"))
        self.assertIsNone(memory.parse_ps_rss(""))

    def test_vm_stat(self):
        text = ("Mach Virtual Memory Statistics: (page size of 16384 bytes)\nPages free:      1000.\n"
                "Pages active:    5000.\nPages inactive:   500.\nPages speculative:  100.\n")
        self.assertEqual(memory.parse_vm_stat(text), 1600 * 16384)
        self.assertIsNone(memory.parse_vm_stat("nonsense"))

    def test_readers_never_raise_and_are_remembered(self):
        memory._cache.clear()
        calls = []
        t = [100.0]

        def reader():
            calls.append(1)
            return 7

        self.assertEqual(memory._cached("x", reader, lambda: t[0]), 7)
        t[0] += 4
        memory._cached("x", reader, lambda: t[0])
        self.assertEqual(len(calls), 1)
        t[0] += 2
        memory._cached("x", reader, lambda: t[0])
        self.assertEqual(len(calls), 2)

        def broken():
            raise OSError("no")
        self.assertIsNone(memory._cached("y", broken, lambda: 0.0))

    def test_this_computer_gives_plausible_figures(self):
        memory._cache.clear()
        used, free = memory.used_bytes(), memory.free_bytes()
        self.assertIsNotNone(used)
        self.assertGreater(used, 5 * MB)
        self.assertLess(used, 4096 * MB)
        self.assertIsNotNone(free)
        self.assertGreater(free, 0)


class Watch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / W.FILE_NAME
        self.used = [100 * MB]
        self.w = W.MemoryWatch(self.path, reader=lambda: self.used[0])

    def test_limits_are_the_planned_ones(self):
        self.assertEqual((W.LIMIT_BYTES, W.HOLD_S, W.COOLDOWN_S, W.PROBLEM_AFTER), (400 * MB, 600, 3600, 3))

    def test_a_restart_is_due_after_ten_minutes_above_the_limit(self):
        self.used[0] = 450 * MB
        self.assertFalse(self.w.sample(T0))
        self.assertFalse(self.w.sample(T0 + 599))
        self.assertTrue(self.w.sample(T0 + 600))

    def test_dropping_below_the_limit_starts_the_count_again(self):
        self.used[0] = 450 * MB
        self.w.sample(T0)
        self.used[0] = 399 * MB
        self.assertFalse(self.w.sample(T0 + 300))
        self.used[0] = 450 * MB
        self.assertFalse(self.w.sample(T0 + 301))
        self.assertFalse(self.w.sample(T0 + 800))
        self.assertTrue(self.w.sample(T0 + 901))

    def test_a_reading_that_cannot_be_made_never_restarts(self):
        self.used[0] = None
        for i in range(30):
            self.assertFalse(self.w.sample(T0 + i * 60))

    def test_the_clock_going_back_restarts_the_count(self):
        self.used[0] = 450 * MB
        self.w.sample(T0)
        self.assertFalse(self.w.sample(T0 - 5000))
        self.assertFalse(self.w.sample(T0 - 5000 + 599))
        self.assertTrue(self.w.sample(T0 - 5000 + 600))

    def test_no_second_restart_within_an_hour(self):
        self.used[0] = 450 * MB
        self.w.sample(T0)
        self.w.record_restart(T0 + 600)
        self.w.sample(T0 + 700)
        self.assertFalse(self.w.sample(T0 + 700 + 900))  # held long enough, but cooling down
        self.assertTrue(self.w.sample(T0 + 600 + 3600))

    def test_three_restarts_in_a_day_are_a_problem_with_the_figures(self):
        self.used[0] = 430 * MB
        self.w.sample(T0)
        for i in range(2):
            self.w.record_restart(T0 + i * 4000)
        self.assertIsNone(self.w.problem(T0 + 9000))
        self.w.record_restart(T0 + 8000)
        text = self.w.problem(T0 + 9000)
        self.assertIn("3 times in 24 hours", text)
        self.assertIn("430 MB", text)
        self.assertIsNone(self.w.problem(T0 + 8000 + 86_400))  # the day has passed

    def test_the_history_survives_a_restart_and_stays_small(self):
        self.used[0] = 450 * MB
        self.w.sample(T0)
        for i in range(6):
            self.w.record_restart(T0 + i * 100)
        data = json.loads(self.path.read_text())
        self.assertEqual(len(data["restarts"]), 3)
        again = W.MemoryWatch(self.path, reader=lambda: 0)
        self.assertEqual(again.restarts(T0 + 600), data["restarts"])

    def test_a_damaged_history_file_is_ignored(self):
        self.path.write_text("{ not json")
        self.assertEqual(W.MemoryWatch(self.path).restarts(T0), [])
        self.path.write_text(json.dumps({"v": 1, "restarts": ["x", [1], [1, 2, 3], [T0, 5]]}))
        self.assertEqual(W.MemoryWatch(self.path).restarts(T0 + 1), [[T0, 5]])


class EngineRestart(unittest.TestCase):
    def setUp(self):
        self.used = [100 * MB]
        self.t = [T0]
        self.restarted = []
        self.events = []
        self.watch = W.MemoryWatch(None, reader=lambda: self.used[0])
        self.engine = Engine(clock=lambda: self.t[0], workers=0, memory=self.watch,
                             on_restart=lambda: self.restarted.append(self.t[0]),
                             on_event=lambda t, lvl, text: self.events.append(text))

    def tick(self, seconds=60):
        self.t[0] += seconds
        return self.engine.tick("shared")

    def test_no_memory_job_without_a_watch(self):
        self.assertEqual([j.name for j in Engine(workers=0).jobs("shared")], [])

    def test_normal_memory_does_nothing(self):
        for _ in range(30):
            self.tick()
        self.assertIsNone(self.engine.pause_reason())
        self.assertFalse(self.engine.restart_ready.is_set())

    def test_high_memory_pauses_new_uploads_then_restarts_when_idle(self):
        self.used[0] = 450 * MB
        self.engine.tick("shared")
        with self.engine._lock:
            self.engine._busy = 1  # an upload is running
        for _ in range(12):
            self.tick()
        self.assertEqual(self.engine.pause_reason(), "Restarting to free memory")
        self.assertFalse(self.engine.restart_ready.is_set())
        self.assertEqual(self.restarted, [])
        with self.engine._lock:
            self.engine._busy = 0  # it finished
        self.tick()
        self.assertTrue(self.engine.restart_ready.is_set())
        self.assertEqual(len(self.restarted), 1)
        self.assertEqual(len(self.watch.restarts(self.t[0])), 1)
        self.assertTrue(any("restarting to free memory" in e for e in self.events))
        self.tick()
        self.assertEqual(len(self.restarted), 1)  # once

    def test_a_restart_does_not_wait_forever_for_an_upload(self):
        self.used[0] = 450 * MB
        self.engine.tick("shared")
        with self.engine._lock:
            self.engine._busy = 1
        for _ in range(11):
            self.tick()
        asked = self.engine._restart_asked
        self.assertIsNotNone(asked)
        self.t[0] = asked + E.RESTART_WAIT_S - 60
        self.engine.tick("shared")
        self.assertFalse(self.engine.restart_ready.is_set())
        self.t[0] = asked + E.RESTART_WAIT_S + 60  # the job runs once a minute
        self.engine.tick("shared")
        self.assertTrue(self.engine.restart_ready.is_set())

    def test_three_restarts_become_a_problem(self):
        for i in range(3):
            self.watch.record_restart(T0 - 1000 + i)
        self.tick()
        self.assertIn("memory", self.engine.problems())

    def test_a_running_worker_counts_as_busy(self):
        inside, release = threading.Event(), threading.Event()

        def step(now):
            inside.set()
            release.wait(5)
            return None

        eng = Engine(workers=1, upload_step=step)
        eng.start()
        try:
            self.assertTrue(inside.wait(5))
            self.assertEqual(eng.busy_workers(), 1)
        finally:
            release.set()
            eng.stop(timeout=10)
        self.assertEqual(eng.busy_workers(), 0)


if __name__ == "__main__":
    unittest.main()
