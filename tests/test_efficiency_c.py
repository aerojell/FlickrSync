"""Efficiency batch C (decision #77): weekly Google Drive cadences, the power gate for heavy jobs, the
footprint model, and the simulation's speed."""
import os
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401
import footprint as FP
from cedarwoodcommon import power
from flickrsync import drives, snapshots
from flickrsync.engine import Engine, Job, HEAVY_OVERDUE_S

DAY = 86_400
WEEK = 7 * DAY


class WeeklyCadenceTest(unittest.TestCase):
    def test_snapshots_and_drive_lists_are_written_at_most_weekly(self):
        self.assertEqual(snapshots.MIN_AGE_S, WEEK)
        self.assertEqual(drives.INDEX_MIN_INTERVAL, WEEK)

    def test_weekly_leaves_about_a_sixth_of_the_hidden_google_drive_space(self):
        """PLAN.md -> Hidden space: 30 days of 8 MB snapshots, 12 MB backups per computer and 15 MB drive lists
        per drive, for two computers and two drives. The model uses the cadence constants the code uses."""
        def model(every):
            return FP.drive_footprint([FP.DriveFile("snapshot", 8 * FP.MB, every),
                                       FP.DriveFile("backup", 12 * FP.MB, every, copies=2),
                                       FP.DriveFile("drive list", 15 * FP.MB, every, copies=2)], days=365)
        daily = model(DAY)
        weekly = model(min(snapshots.MIN_AGE_S, drives.INDEX_MIN_INTERVAL))
        self.assertGreater(daily.peak_hidden, 1_500 * FP.MB)  # the worry that started decision #77
        self.assertLess(weekly.peak_hidden, 400 * FP.MB)  # ... against the ~400 MB the plan counted
        self.assertGreaterEqual(daily.peak_hidden / weekly.peak_hidden, 5)
        self.assertGreaterEqual(daily.writes / weekly.writes, 6.5)  # and about 7x fewer uploads by Drive


class FootprintModelTest(unittest.TestCase):
    def test_a_file_rewritten_daily_keeps_thirty_hidden_copies(self):
        m = FP.drive_footprint([FP.DriveFile("x", 10, DAY)], days=100)
        self.assertEqual((m.current, m.hidden), (10, 300))

    def test_nothing_is_hidden_if_the_file_is_never_replaced_inside_the_window(self):
        m = FP.drive_footprint([FP.DriveFile("x", 10, 60 * DAY)], days=100)
        self.assertEqual(m.hidden, 0)

    def test_the_first_write_replaces_nothing(self):
        m = FP.drive_footprint([FP.DriveFile("x", 10, DAY)], days=1)
        self.assertEqual(m.hidden, 10)  # one replacement in the first two writes (day 0 and day 1)
        self.assertEqual(m.writes, 2)

    def test_copies_multiply_and_keep_days_matters(self):
        one = FP.drive_footprint([FP.DriveFile("x", 10, DAY)], days=100, keep_days=10).hidden
        two = FP.drive_footprint([FP.DriveFile("x", 10, DAY, copies=2)], days=100, keep_days=10).hidden
        self.assertEqual((one, two), (100, 200))

    def test_a_bad_interval_is_refused(self):
        with self.assertRaises(ValueError):
            FP.drive_footprint([FP.DriveFile("x", 10, 0)], days=2)


class PowerReadersTest(unittest.TestCase):
    def test_pmset(self):
        self.assertTrue(power.parse_pmset("Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1) 80%"))
        self.assertFalse(power.parse_pmset("Now drawing from 'AC Power'\n -InternalBattery-0 99%; charged"))
        self.assertIsNone(power.parse_pmset(""))
        self.assertIsNone(power.parse_pmset("something else"))

    def test_windows_flags(self):
        self.assertTrue(power.parse_windows(0, 8))
        self.assertFalse(power.parse_windows(1, 8))
        self.assertIsNone(power.parse_windows(255, 255))
        self.assertFalse(power.parse_windows(0, 128))  # no battery at all: always "plugged in"

    def supply(self, root, name, **files):
        d = Path(root) / name
        d.mkdir()
        for k, v in files.items():
            (d / k).write_text(v)

    def test_linux_sysfs(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertIsNone(power.read_sysfs(Path(t)))  # nothing there (a desktop or a virtual machine)
            self.supply(t, "BAT0", type="Battery\n", status="Discharging\n")
            self.assertTrue(power.read_sysfs(Path(t)))
            self.supply(t, "AC", type="Mains\n", online="1\n")
            self.assertFalse(power.read_sysfs(Path(t)))  # a charger is connected

    def test_linux_unknown_battery_state_and_device_batteries(self):
        with tempfile.TemporaryDirectory() as t:
            self.supply(t, "BAT0", type="Battery\n", status="Unknown\n")
            self.assertIsNone(power.read_sysfs(Path(t)))
            self.supply(t, "hid-mouse", type="Battery\n", scope="Device\n", status="Discharging\n")
            self.assertIsNone(power.read_sysfs(Path(t)))  # a mouse battery is not this computer
        self.assertIsNone(power.read_sysfs(Path("/no/such/folder")))

    def test_the_answers_and_what_counts_as_plugged_in(self):
        self.assertFalse(power.on_battery(reader=lambda: False))
        self.assertTrue(power.on_battery(reader=lambda: True))
        self.assertIsNone(power.on_battery(reader=lambda: None))

    def test_the_real_reader_never_raises(self):
        self.assertIn(power.read_now(), (True, False, None))
        self.assertIn(power.on_power(), (True, False))


class Clock:
    def __init__(self, t=10_000):
        self.t = t

    def __call__(self):
        return self.t


class HeavyGateTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.plugged = False
        self.engine = Engine(clock=self.clock, workers=0, on_power=lambda: self.plugged)
        self.runs = []

    def job(self, name, **kw):
        return self.engine.add("catalog", Job(name, lambda now: self.runs.append((name, now)), 100, **kw))

    def test_a_heavy_job_waits_on_battery_and_runs_when_plugged_in(self):
        self.job("heavy", heavy=True)
        self.job("light")
        self.assertEqual(self.engine.tick("catalog"), ["light"])
        self.clock.t += 60
        self.assertEqual(self.engine.tick("catalog"), [])  # light is not due again, heavy still held
        self.plugged = True
        self.clock.t += 31
        self.assertEqual(self.engine.tick("catalog"), ["heavy"])  # light (every 100 s) is not due yet

    def test_a_badly_overdue_heavy_job_runs_on_battery_anyway(self):
        job = self.job("heavy", heavy=True, overdue_s=3600)
        start = self.clock.t
        self.assertEqual(self.engine.tick("catalog"), [])
        for _ in range(130):  # polled every 30 s while held
            self.clock.t += 30
            if self.clock.t - start >= 3600:
                break
            self.assertEqual(self.engine.tick("catalog"), [])
        self.assertEqual(self.engine.tick("catalog"), ["heavy"])
        self.assertIsNone(job.held_since)  # forgotten once it has run

    def test_the_status_bar_can_ask_whether_a_job_waits_for_power(self):
        self.job("heavy", heavy=True)
        self.job("light")
        self.assertFalse(self.engine.held_on_battery("heavy"))  # not due yet
        self.engine.tick("catalog")
        self.assertEqual([self.engine.held_on_battery(n) for n in ("heavy", "light")], [True, False])
        self.plugged = True  # said at once, not at the job's next look
        self.assertFalse(self.engine.held_on_battery("heavy"))

    def test_make_due_doesnt_skip_the_battery_hold(self):
        job = self.job("heavy", heavy=True, overdue_s=3600)
        self.engine.make_due("heavy")  # before it was ever held: next_t is 0, which must not count as "due since 1970"
        self.assertEqual(self.engine.tick("catalog"), [])
        self.assertEqual(job.held_since, self.clock.t)
        self.clock.t += 31
        self.plugged = True
        self.assertEqual(self.engine.tick("catalog"), ["heavy"])

    def test_the_wait_counts_from_when_the_job_was_due_not_from_each_look(self):
        job = self.job("heavy", heavy=True, overdue_s=300)
        self.assertEqual(self.engine.tick("catalog"), [])
        due = self.clock.t
        self.assertEqual(job.held_since, due)
        self.clock.t += 299
        self.assertEqual(self.engine.tick("catalog"), [])
        self.assertEqual(job.held_since, due)  # looking again does not restart the wait
        self.clock.t += 31
        self.assertEqual(self.engine.tick("catalog"), ["heavy"])

    def test_the_default_overdue_time_is_six_hours(self):
        self.assertEqual(HEAVY_OVERDUE_S, 6 * 3600)
        self.assertFalse(self.engine.heavy_ok())
        self.assertFalse(self.engine.heavy_ok(since=self.clock.t - 6 * 3600 + 1))
        self.assertTrue(self.engine.heavy_ok(since=self.clock.t - 6 * 3600))
        self.plugged = True
        self.assertTrue(self.engine.heavy_ok())

    def test_only_jobs_marked_heavy_are_held(self):
        self.job("light")
        self.assertEqual(self.engine.tick("catalog"), ["light"])  # on battery, but not heavy


class SimulationSpeedTest(unittest.TestCase):
    def test_the_seeds_of_one_test_run_side_by_side(self):
        import test_simulation as TS
        self.assertGreater(TS.Sim.THREADS, 1)
        self.assertEqual(len(TS.Sim.SEEDS), 12 if os.environ.get("FLICKRSYNC_SLOW_TESTS") else 2)


if __name__ == "__main__":
    unittest.main()
