"""Item 1 (stuck first scan, 18 Dec): a job stuck in a call to the system, or a folder waiting for its first scan, is
written to the log with what it needs, once; scans of new folders are logged when they start and end."""
import threading
import unittest
from unittest import mock

import support  # noqa: F401  (makes the repository importable)
from flickrsync import db as D
from flickrsync import jobs as J
from flickrsync.engine import Job
from test_jobs import JobsBase
from test_services import NOW


class Blocked:
    """A job that stays inside a call until released, like a call to a drive that does not answer."""

    def __init__(self):
        self.inside = threading.Event()
        self.release = threading.Event()

    def stuck_in_the_system(self, now):
        self.inside.set()
        self.release.wait(10)


class Watchdog(JobsBase):
    def run_blocked(self):
        s = self.build()
        blocked = Blocked()
        job = self.engine.add("watcher", Job("stuck", blocked.stuck_in_the_system, 1000))
        t = threading.Thread(target=self.engine.tick, args=("watcher", NOW), daemon=True)
        t.start()
        self.assertTrue(blocked.inside.wait(5))
        self.addCleanup(lambda: (blocked.release.set(), t.join(5)))
        return s, job

    def test_a_job_stuck_in_a_call_shows_how_long_and_where(self):
        s, job = self.run_blocked()
        running = dict((j.name, secs) for j, secs in self.engine.running_jobs())
        self.assertIn("stuck", running)
        self.assertIn("stuck_in_the_system", self.engine.where(job))

    def test_the_watchdog_runs_on_its_own_thread_while_a_job_of_another_group_is_stuck(self):
        s, job = self.run_blocked()
        seen = threading.Event()
        self.engine.watchdog = lambda now: seen.set()
        self.engine.watchdog_every = 0.05
        t = threading.Thread(target=self.engine._watchdog_loop, daemon=True)
        t.start()
        self.assertTrue(seen.wait(5))  # it ran although the watcher thread is stuck in "stuck"
        self.engine._stop.set()
        t.join(5)
        self.engine._stop.clear()

    def test_the_engine_starts_the_watchdog_thread(self):
        s = self.build()
        self.assertIs(self.engine.watchdog.__func__, J.Jobs.watchdog)  # set up by install()
        self.assertEqual(self.engine.watchdog_every, J.WATCHDOG_EVERY)

    def test_a_job_that_is_not_running_is_not_listed(self):
        s = self.build()
        self.engine.tick("watcher", NOW)
        self.assertEqual([j.name for j, _s in self.engine.running_jobs()], [])

    def test_a_long_job_is_logged_once_with_its_place(self):
        s, job = self.run_blocked()
        with mock.patch.object(J, "LONG_JOB_S", -1):
            with self.assertLogs("flickrsync.jobs", "WARNING") as logs:
                s.jobs.watchdog(NOW + 10)
                s.jobs.watchdog(NOW + 70)  # not again while it is still running
        text = "\n".join(logs.output)
        self.assertEqual(text.count("job stuck has been running"), 1)
        self.assertIn("stuck_in_the_system", text)

    def test_a_folder_waiting_for_its_first_scan_is_logged_once(self):
        s = self.build()
        fid = self.add_folder(D.MODE.ONCE)
        with self.assertLogs("flickrsync.jobs", "WARNING") as logs:
            s.jobs.watchdog(NOW + 30)  # not long enough yet
            s.jobs.watchdog(NOW + 200)
            s.jobs.watchdog(NOW + 260)
        self.assertEqual(len([line for line in logs.output if "first scan" in line]), 1)
        self.assertIn(f"folder {fid} ", logs.output[0])

    def test_a_scanned_folder_is_not_logged_as_waiting(self):
        s = self.build()
        self.add_folder(D.MODE.ONCE)
        self.make("a.jpg")
        self.tick("watcher")
        with self.assertNoLogs("flickrsync.jobs", "WARNING"):
            s.jobs.watchdog(NOW + 500)

    def test_a_first_scan_is_logged_at_its_start_and_end(self):
        s = self.build()
        fid = self.add_folder(D.MODE.ONCE)
        self.make("a.jpg")
        with self.assertLogs("flickrsync.jobs", "INFO") as logs:
            self.tick("watcher")
        text = "\n".join(logs.output)
        self.assertIn(f"scan of folder {fid} starts (first)", text)
        self.assertIn(f"scan of folder {fid} ends: ok", text)


if __name__ == "__main__":
    unittest.main()
