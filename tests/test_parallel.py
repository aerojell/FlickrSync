"""flickrsync.parallel: how many uploads at once, and the speed cap."""
import unittest

import support  # noqa: F401
from flickrsync import parallel as P
from flickrsync.parallel import Job

MB = 1 << 20
SMALL = Job(size=5 * MB)


class Controller(unittest.TestCase):
    def make(self, setting="auto", cap=0, room=True):
        self.setting, self.cap, self.room = setting, cap, room
        return P.Parallelism(lambda: self.setting, lambda: self.cap, lambda level: self.room)

    def window(self, p, t, n=10, size=5 * MB, secs=10.0):
        """Start a window at ``t``, finish ``n`` uploads in it, and judge it at ``t + 600``."""
        p.limit(t)
        for _ in range(n):
            p.finished(t + 1, Job(size=size), True, secs)
        return p.limit(t + P.WINDOW_S), t + P.WINDOW_S

    def test_a_fixed_setting_is_kept(self):
        p = self.make(setting=3)
        self.assertEqual(p.limit(0), 3)
        p.finished(0, SMALL, False, 1.0)  # an error doesn't change a fixed setting
        self.assertEqual(p.limit(1), 3)

    def test_automatic_starts_at_two_and_a_cap_holds_it_at_one(self):
        p = self.make()
        self.assertEqual(p.limit(0), 2)
        self.cap = 500
        self.assertEqual(p.limit(1), 1)

    def test_a_429_or_error_goes_to_one_and_climbs_after_half_an_hour(self):
        p = self.make()
        p.limit(0)
        p.finished(5, SMALL, False, 1.0)
        self.assertEqual(p.limit(6), 1)
        self.assertEqual(p.limit(P.COOLDOWN_S - 1), 1)
        # while it waits, windows at level 1 are measured but never step up
        lim, t = self.window(p, 10, n=10)
        self.assertEqual(lim, 1)
        lim, t = self.window(p, P.COOLDOWN_S + 1, n=10)  # a window that ends after the cooldown
        self.assertEqual(lim, 2)

    def test_it_climbs_only_while_each_step_is_at_least_15_percent_faster(self):
        p = self.make()
        p.finished(0, SMALL, False, 1.0)  # to level 1
        lim, t = self.window(p, P.COOLDOWN_S, n=10)  # level 1 at 60 an hour; then up to 2
        t0 = P.COOLDOWN_S + P.WINDOW_S
        self.assertEqual(p.level, 2)
        lim, t = self.window(p, t0, n=14)  # 84 an hour: 40% faster
        self.assertEqual(lim, 3)
        lim, t = self.window(p, t, n=15)  # 90 an hour: less than 15% over 84 -> back down
        self.assertEqual(lim, 2)

    def test_it_probes_up_from_two_when_nothing_is_known_about_one(self):
        p = self.make()
        lim, t = self.window(p, 0, n=30)  # 180 an hour at level 2: try 3
        self.assertEqual(lim, 3)
        lim, t = self.window(p, t, n=45)  # 270 an hour: 50% faster, so on to 4
        self.assertEqual(lim, 4)

    def test_a_failed_probe_goes_back_to_two_and_waits_an_hour(self):
        p = self.make()
        lim, t = self.window(p, 0, n=30)
        self.assertEqual(lim, 3)
        lim, t = self.window(p, t, n=31)  # 186 an hour: under 15% faster
        self.assertEqual(lim, 2)
        back = t
        while t < back + P.PROBE_BACKOFF_S - P.WINDOW_S:  # windows at 2 for the next hour change nothing
            lim, t = self.window(p, t, n=30)
            self.assertEqual(lim, 2)
        lim, t = self.window(p, t, n=30)
        self.assertEqual(lim, 3)  # the hour is over: probe again

    def test_a_probe_still_needs_api_room(self):
        p = self.make(room=False)
        lim, t = self.window(p, 0, n=30)
        self.assertEqual(lim, 2)

    def test_a_saturated_connection_doesnt_climb(self):
        p = self.make()
        p.finished(0, SMALL, False, 1.0)
        self.window(p, P.COOLDOWN_S, n=10, secs=10.0)  # level 1: 0.5 MB/s each, then to 2
        lim, t = self.window(p, P.COOLDOWN_S + P.WINDOW_S, n=14, secs=20.0)  # faster overall but each upload slower
        self.assertEqual(lim, 2)

    def test_no_api_room_doesnt_climb(self):
        p = self.make(room=False)
        p.finished(0, SMALL, False, 1.0)
        lim, t = self.window(p, P.COOLDOWN_S, n=10)
        self.assertEqual(lim, 1)

    def test_windows_with_a_large_file_or_an_empty_queue_say_nothing(self):
        p = self.make()
        p.finished(0, SMALL, False, 1.0)
        self.window(p, P.COOLDOWN_S, n=10)  # level 2 now, level 1 measured
        t = P.COOLDOWN_S + P.WINDOW_S
        p.limit(t)
        for _ in range(30):
            p.finished(t + 1, SMALL, True, 5.0)
        p.finished(t + 2, Job(size=100 * MB), True, 60.0)
        self.assertEqual(p.limit(t + P.WINDOW_S), 2)
        t += P.WINDOW_S
        p.limit(t)
        for _ in range(30):
            p.finished(t + 1, SMALL, True, 5.0)
        p.starved()
        self.assertEqual(p.limit(t + P.WINDOW_S), 2)

    def test_too_few_uploads_in_a_window_say_nothing(self):
        p = self.make()
        lim, t = self.window(p, 0, n=1)
        self.assertEqual(lim, 2)

    def test_what_settings_shows_for_automatic(self):
        p = self.make()
        self.assertEqual(p.current(0), (2, None))  # nothing judged yet
        _, t = self.window(p, 0, n=20)
        self.assertEqual(p.level, 3)
        self.assertEqual(p.current(t), (3, None))  # a new level has no figure of its own yet
        _, t = self.window(p, t, n=10)  # three was no faster, so back to two, which was measured at 120 an hour
        self.assertEqual(p.current(t), (2, 120.0))
        self.assertEqual(p.current(t, large=True), (1, None))
        p.level = P.MAX_LEVEL
        self.assertEqual(p.current(t, removable=True), (P.REMOVABLE_MAX, None))
        self.assertEqual(p.current(t), (P.MAX_LEVEL, None))
        self.cap = 500
        self.assertEqual(p.current(t), (1, None))

    def test_reading_the_level_never_moves_it_and_a_fixed_setting_says_nothing(self):
        p = self.make()
        p.limit(0)
        for _ in range(20):
            p.finished(1, SMALL, True, 10.0)
        self.assertEqual(p.current(P.WINDOW_S * 2), (2, None))
        self.assertEqual(p.level, 2)
        p.finished(5, SMALL, False, 1.0)
        self.assertEqual(p.current(6), (1, None))  # after an error
        self.assertIsNone(self.make(setting=3).current(0))

    def test_the_number_at_once_is_respected(self):
        p = self.make(setting=2)
        self.assertTrue(p.allow(0, [SMALL], SMALL))
        self.assertFalse(p.allow(0, [SMALL, SMALL], SMALL))

    def test_a_large_file_runs_alone(self):
        p = self.make(setting=4)
        big = Job(size=30 * MB)
        self.assertTrue(p.allow(0, [], big))
        self.assertFalse(p.allow(0, [SMALL], big))
        self.assertFalse(p.allow(0, [big], SMALL))

    def test_at_most_two_from_removable_drives(self):
        p = self.make(setting=4)
        usb = Job(size=MB, removable=True)
        self.assertTrue(p.allow(0, [usb], usb))
        self.assertFalse(p.allow(0, [usb, usb], usb))
        self.assertTrue(p.allow(0, [usb, usb], SMALL))  # an internal drive can still use a third

    def test_heic_conversions_one_at_a_time_unless_memory_allows_two(self):
        slots = [1]
        p = P.Parallelism(lambda: 4, heic_slots=lambda: slots[0])
        heic = Job(size=MB, heic=True)
        self.assertFalse(p.allow(0, [heic], heic))
        slots[0] = 2
        self.assertTrue(p.allow(0, [heic], heic))
        self.assertFalse(p.allow(0, [heic, heic], heic))


class Limiter(unittest.TestCase):
    def setUp(self):
        self.t = 0.0
        self.slept = []

        def sleep(s):
            self.slept.append(s)
            self.t += s
        self.cap = 100
        self.lim = P.SpeedLimiter(lambda: self.cap, clock=lambda: self.t, sleep=sleep)

    def test_no_cap_no_wait(self):
        self.cap = 0
        self.assertEqual(self.lim.take(10 * MB), 0.0)
        self.assertEqual(self.slept, [])

    def test_bytes_are_paced_to_the_cap_across_uploads(self):
        for _ in range(4):
            self.lim.take(100 * 1024)  # 100 KB at 100 KB/s
        self.assertAlmostEqual(sum(self.slept), 3.0, places=6)  # the first is free, the next three wait 1 s each

    def test_the_cap_can_change_while_running(self):
        self.lim.take(100 * 1024)
        self.cap = 200
        self.lim.take(100 * 1024)
        self.assertAlmostEqual(sum(self.slept), 1.0, places=6)

    def test_idle_time_isnt_banked(self):
        self.lim.take(100 * 1024)
        self.t += 60
        self.lim.take(100 * 1024)
        self.assertEqual(self.slept, [])

    def test_throttled_file_reads_through_the_limiter(self):
        import io
        f = P.Throttled(io.BytesIO(b"x" * 300 * 1024), self.lim)
        got = b""
        while True:
            chunk = f.read(100 * 1024)
            if not chunk:
                break
            got += chunk
        self.assertEqual(len(got), 300 * 1024)
        self.assertAlmostEqual(sum(self.slept), 2.0, places=6)


if __name__ == "__main__":
    unittest.main()
