"""flickrsync.stats: the activity clock and the time-to-finish estimate (decision #82)."""
import os
import tempfile
import time
import unittest
from pathlib import Path

import support  # noqa: F401
from flickrsync import db as D
from flickrsync import stats as S
from flickrsync.db import KIND, REASON, STATUS

NOW = 1_800_000_000 // 3600 * 3600  # on the hour
HOUR, DAY = 3600, 86400
MB = 1_000_000
A, V = 2.0, 1.0 * MB  # the "real" overhead (s) and speed (bytes/s) the synthetic uploads follow
SLOW = bool(os.environ.get("FLICKRSYNC_SLOW_TESTS"))


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = D.Database(Path(tmp.name) / "data")
        self.addCleanup(self.db.close)
        self.est = S.Estimator(self.db)
        self._fid = {}

    # ---- data

    def uploads(self, n, *, ago_days=1.0, kind=KIND.photo, a=A, v=V, spread_days=0.5, sizes=None, outcome=S.UPLOADED,
                hash_ms=0, check_ms=0, cap=0):
        """``n`` statistics rows that follow ``seconds = a + size / v`` (sent in ``upload_ms``)."""
        for i in range(n):
            size = (sizes[i % len(sizes)] if sizes else int((0.5 + (i * 37 % 16) * 0.5) * MB))
            t = int(NOW - ago_days * DAY + (i / max(1, n)) * spread_days * DAY)
            ms = int((a + size / v) * 1000) if outcome == S.UPLOADED else None
            S.record(self.db, t, kind, size, outcome, hash_ms=hash_ms, check_ms=check_ms, upload_ms=ms, wait_ms=0,
                     cap_kbs=cap)

    def hours(self, count, *, ago_hours=1, running=3600, idle=0, paused=0, allowance=0, shared=0, off=0):
        """``count`` consecutive hours ending ``ago_hours`` before now."""
        with self.db.transaction() as con:
            for i in range(count):
                h = NOW // 3600 - ago_hours - i
                con.execute("INSERT OR REPLACE INTO activity_hours VALUES (?,?,?,?,?,?,?)",
                            (h, running, idle, paused, allowance, shared, off))

    def folder(self, path="C:/photos"):
        if path not in self._fid:
            with self.db.transaction() as con:
                self._fid[path] = con.execute(
                    "INSERT INTO folders (path, vol, mode, added_t, scan_t) VALUES (?, 'V1', 0, 1, 5)",
                    (path,)).lastrowid
        return self._fid[path]

    def files(self, n, status=STATUS.QUEUED, size=4 * MB, kind=KIND.photo, folder="C:/photos", reason=None):
        fid = self.folder(folder)
        with self.db.transaction() as con:
            did = con.execute("INSERT OR IGNORE INTO dirs (folder_id, path, mtime) VALUES (?, '', 1)", (fid,)).lastrowid
            did = con.execute("SELECT id FROM dirs WHERE folder_id = ? AND path = ''", (fid,)).fetchone()[0]
            base = con.execute("SELECT coalesce(max(id), 0) FROM files").fetchone()[0]
            con.executemany("INSERT INTO files (dir_id, name, size, mtime, kind, status, status_t, reason) "
                            "VALUES (?, ?, ?, 1, ?, ?, 1, ?)",
                            [(did, f"f{base + i}.jpg", size, kind, status, reason) for i in range(n)])
        return fid

    def estimate(self, **kw):
        online = kw.pop("online", None)
        return self.est.estimate(NOW, set(self._fid.values()) if online is None else online, **kw)


class Fitting(unittest.TestCase):
    def points(self, a=A, b=1 / V, sizes=(MB, 2 * MB, 5 * MB, 9 * MB)):
        return [(float(s), a + s * b, 1.0) for s in sizes]

    def test_recovers_overhead_and_speed(self):
        f = S.fit_line(self.points())
        self.assertAlmostEqual(f.overhead_s, A, places=6)
        self.assertAlmostEqual(f.speed_bps, V, delta=1)

    def test_same_sizes_give_a_plain_ratio(self):
        f = S.fit_line([(float(MB), 3.0, 1.0)] * 5)
        self.assertEqual(f.overhead_s, 0.0)
        self.assertAlmostEqual(f.seconds(1, MB), 3.0)

    def test_a_negative_slope_falls_back_to_the_ratio(self):
        f = S.fit_line([(float(MB), 9.0, 1.0), (2.0 * MB, 5.0, 1.0), (3.0 * MB, 1.0, 1.0)])
        self.assertGreater(f.s_per_byte, 0)
        self.assertEqual(f.overhead_s, 0.0)

    def test_negative_overhead_gives_a_line_through_the_origin(self):
        f = S.fit_line([(float(s), s / V - 0.5, 1.0) for s in (MB, 2 * MB, 3 * MB, 4 * MB)])
        self.assertEqual(f.overhead_s, 0.0)
        self.assertGreater(f.s_per_byte, 0)

    def test_newer_points_count_more(self):
        old = [(float(s), 10.0 + s / V, 0.5 ** (6 / 2)) for s in (MB, 2 * MB, 3 * MB, 4 * MB)]  # six days old, slow
        new = [(float(s), 1.0 + s / V, 1.0) for s in (MB, 2 * MB, 3 * MB, 4 * MB)]
        f = S.fit_line(old + new)
        self.assertLess(abs(f.overhead_s - 1.0), abs(f.overhead_s - 10.0))

    def test_nothing_to_fit(self):
        self.assertIsNone(S.fit_line([]))

    def test_percentile(self):
        self.assertEqual(S.percentile([1, 2, 3, 4, 5], 0.5), 3)
        self.assertEqual(S.percentile([1, 2, 3, 4, 5], 0.25), 2)
        self.assertEqual(S.percentile([7], 0.9), 7)


class Estimating(Base):
    def ready(self, queued=100, size=4 * MB):
        """A learned history (7 days, running all the time) and ``queued`` files waiting."""
        self.uploads(60, ago_days=3, spread_days=2)
        self.hours(24 * 7)
        self.files(queued, STATUS.QUEUED, size=size)

    def test_ready_estimate_matches_the_model(self):
        self.ready()
        e = self.estimate()
        self.assertEqual(e.state, S.READY)
        # 100 files of 4 MB at 2 s overhead and 1 MB/s: 6 s each; one upload at a time; always running
        self.assertAlmostEqual(e.active_s, 600, delta=10)
        self.assertAlmostEqual(e.wall_s, e.active_s / e.duty, places=3)
        self.assertEqual(e.finish_t, int(NOW + e.wall_s))
        self.assertEqual((e.left_n, e.left_bytes), (100, 400 * MB))
        self.assertEqual(e.expected_uploads, 100)  # already checked: they all upload
        self.assertEqual(e.history_s, 7 * DAY)  # capped at the 14-day window; here 7 days of activity

    def test_files_not_yet_checked_upload_at_the_recent_share(self):
        self.uploads(30, ago_days=2)
        self.uploads(70, ago_days=2, outcome=S.ON_FLICKR, kind=KIND.photo)
        self.hours(48)
        self.files(100, STATUS.PENDING)
        e = self.estimate()
        self.assertAlmostEqual(e.upload_share, 0.30)
        self.assertAlmostEqual(e.expected_uploads, 30)
        self.assertAlmostEqual(e.expected_bytes, 30 * 4 * MB)

    def test_checking_time_counts_for_files_not_yet_checked(self):
        self.uploads(30, ago_days=2, hash_ms=1000, check_ms=1000)
        self.hours(48)
        self.files(10, STATUS.PENDING, size=MB)
        with_check = self.estimate().active_s
        self.est.db.con.execute("UPDATE upload_stats SET hash_ms = 0, check_ms = 0")
        self.assertAlmostEqual(with_check - self.estimate().active_s, 10 * 2.0, delta=0.5)

    def test_photos_and_videos_are_fitted_apart(self):
        self.uploads(30, ago_days=2, kind=KIND.photo, v=2 * MB, a=1.0)
        self.uploads(30, ago_days=2, kind=KIND.video, v=0.5 * MB, a=5.0, sizes=[20 * MB, 40 * MB, 60 * MB])
        self.hours(48)
        self.files(10, STATUS.QUEUED, size=4 * MB, kind=KIND.photo)
        photos = self.estimate().active_s
        self.files(10, STATUS.QUEUED, size=40 * MB, kind=KIND.video)
        both = self.estimate().active_s
        self.assertAlmostEqual(photos, 10 * (1 + 4 / 2), delta=0.5)
        self.assertAlmostEqual(both - photos, 10 * (5 + 40 / 0.5), delta=1)

    def test_a_lower_speed_cap_lengthens_it(self):
        self.ready()
        free = self.estimate().active_s
        capped = self.estimate(cap_kbs=100)  # 100 KB/s, far under the measured 1 MB/s
        self.assertAlmostEqual(capped.active_s, 400 * MB / (100 * 1024), delta=1)
        self.assertGreater(capped.active_s, free)
        self.assertEqual(self.estimate(cap_kbs=100_000).active_s, free)  # a cap above the speed changes nothing

    def test_the_api_allowance_can_be_the_limit(self):
        self.ready(queued=50, size=MB)
        free = self.estimate()
        self.assertFalse(free.api_limited)
        limited = self.estimate(allowance_per_hour=20)  # 50 uploads x 2 calls / 20 per hour = 5 hours
        self.assertTrue(limited.api_limited)
        self.assertAlmostEqual(limited.active_s, 5 * HOUR)
        self.assertFalse(self.estimate(allowance_per_hour=100_000).api_limited)

    def test_parallel_uploads_shorten_the_wall_clock_time(self):
        self.uploads(40, ago_days=1)
        total = sum((A + s / V) for s in [int((0.5 + (i * 37 % 16) * 0.5) * MB) for i in range(40)])
        self.hours(1, running=int(total / 4), ago_hours=10)  # four uploads at a time
        self.files(40, STATUS.QUEUED, size=4 * MB)
        e = self.estimate()
        self.assertAlmostEqual(e.concurrency, 4.0, delta=0.1)
        self.assertAlmostEqual(e.active_s, 40 * 6 / e.concurrency, delta=5)

    def test_running_time_scales_the_wall_clock(self):
        self.ready()
        full = self.estimate()
        self.db.con.execute("UPDATE activity_hours SET running_s = 1800, off_s = 1800")
        half = self.estimate()
        self.assertAlmostEqual(half.duty, 0.5)
        self.assertAlmostEqual(half.wall_s / full.wall_s, 2.0, delta=0.05)

    def test_idle_and_allowance_time_do_not_count_against_running_time(self):
        self.ready()
        self.db.con.execute("UPDATE activity_hours SET running_s = 1800, idle_s = 900, allowance_s = 900")
        self.assertAlmostEqual(self.estimate().duty, 1.0)

    def test_paused_time_counts_against_it(self):
        self.ready()
        self.db.con.execute("UPDATE activity_hours SET running_s = 2700, paused_s = 900")
        self.assertAlmostEqual(self.estimate().duty, 0.75)

    def test_running_time_uses_14_days_and_speed_only_7(self):
        self.uploads(60, ago_days=3, spread_days=2)
        self.hours(24 * 12, running=3600, ago_hours=24 * 2)  # busy 2-14 days ago
        self.hours(24 * 2, running=0, off=3600)  # off for the last two days
        self.files(10, STATUS.QUEUED)
        self.assertAlmostEqual(self.estimate().duty, 12 / 14, places=2)

    def test_less_history_than_a_window_uses_what_there_is(self):
        self.uploads(25, ago_days=1)
        self.hours(5 * 24 + 18, ago_hours=1)
        self.files(5)
        e = self.estimate()
        self.assertEqual(e.state, S.READY)
        self.assertAlmostEqual(e.history_s, 5 * DAY + 18 * HOUR + HOUR, delta=2 * HOUR + DAY)

    def test_not_enough_data_gives_a_rough_figure(self):
        self.uploads(10, ago_days=1)
        self.hours(10)
        self.files(20)
        e = self.estimate()
        self.assertEqual(e.state, S.ESTIMATING)
        self.assertIsNotNone(e.wall_s)  # marked rough by the state
        self.assertIsNone(e.range_s)

    def test_under_an_hour_of_running_is_not_enough(self):
        self.uploads(40, ago_days=1)
        self.hours(1, running=1800)
        self.files(20)
        self.assertEqual(self.estimate().state, S.ESTIMATING)

    def test_nothing_to_learn_from(self):
        self.files(20)
        e = self.estimate()
        self.assertEqual((e.state, e.wall_s, e.finish_t), (S.ESTIMATING, None, None))

    def test_nothing_left(self):
        self.ready(queued=0)
        e = self.estimate()
        self.assertEqual((e.state, e.finish_t, e.left_n), (S.NOTHING_LEFT, None, 0))

    def test_an_empty_database(self):
        e = self.estimate(online=set())
        self.assertEqual(e.state, S.NOTHING_LEFT)
        self.assertEqual(e.per_day, [])

    def test_unplugged_drives_are_left_out_and_reported(self):
        self.ready(queued=10)
        self.files(30, STATUS.QUEUED, folder="E:/camera")
        e = self.estimate(online={self.folder("C:/photos")})
        self.assertEqual(e.left_n, 10)
        [off] = e.offline
        self.assertEqual((off["path"], off["left_n"]), ("E:/camera", 30))
        self.assertAlmostEqual(off["wall_s"], 30 * 6 / e.duty, delta=5)
        both = self.estimate()  # plugged in: no longer listed, and counted
        self.assertEqual((both.left_n, both.offline), (40, []))

    def test_each_plugged_in_folder_has_its_own_time_left(self):
        self.ready(queued=10)
        self.files(30, STATUS.QUEUED, folder="D:/scans")
        self.files(5, STATUS.QUEUED, folder="E:/camera")
        photos, scans = self.folder("C:/photos"), self.folder("D:/scans")
        e = self.estimate(online={photos, scans})
        self.assertEqual(set(e.folder_s), {photos, scans})  # not the unplugged one
        self.assertAlmostEqual(e.folder_s[scans], 30 * 6 / e.duty, delta=5)
        self.assertAlmostEqual(e.folder_s[photos], 10 * 6 / e.duty, delta=5)

    def test_no_folder_time_until_there_is_enough_history(self):
        self.uploads(1)
        self.files(10, STATUS.QUEUED)
        e = self.estimate()
        self.assertEqual((e.state, e.folder_s), (S.ESTIMATING, {}))

    def test_only_unplugged_files_left(self):
        self.ready(queued=0)
        self.files(30, STATUS.QUEUED, folder="E:/camera")
        e = self.estimate(online={self.folder("C:/photos")})
        self.assertEqual(e.state, S.NOTHING_LEFT)
        self.assertEqual(len(e.offline), 1)

    def test_review_and_problem_files_are_not_left_to_check(self):
        self.ready(queued=10)
        self.files(7, STATUS.REVIEW)
        self.files(3, STATUS.PROBLEM)
        e = self.estimate()
        self.assertEqual(e.left_n, 10)
        self.assertEqual(e.review_n, 7)

    def test_files_claimed_by_another_computer_are_not_left(self):
        self.ready(queued=10)
        self.files(25, STATUS.SKIPPED, reason=REASON.CLAIMED_BY_OTHER)
        self.assertEqual(self.estimate().left_n, 10)

    def test_files_being_uploaded_and_settling_are_left(self):
        self.ready(queued=0)
        self.files(4, STATUS.CLAIMED)
        self.files(2, STATUS.UPLOADING)
        self.assertEqual(self.estimate().left_n, 6)

    def test_uploaded_so_far(self):
        self.ready(queued=1)
        self.files(12, STATUS.UPLOADED)
        self.assertEqual(self.estimate().uploaded_total, 12)

    def test_speed_and_rate_facts(self):
        self.ready()
        e = self.estimate()
        self.assertGreater(e.speed_bps, 0)
        self.assertGreater(e.files_per_hour, 0)


class Range(Base):
    def build(self, rates):
        """One active hour per rate (bytes uploaded in that hour), each with 1,000 running seconds."""
        for i, bytes_ in enumerate(rates):
            h = NOW // 3600 - 2 - i
            self.hours(1, ago_hours=2 + i, running=1000)
            self.db.con.execute("INSERT INTO upload_stats (t, kind, size, outcome, upload_ms, wait_ms, cap_kbs) "
                                "VALUES (?, 0, ?, 0, ?, 0, 0)", (h * 3600 + 10, bytes_, int((A + bytes_ / V) * 1000)))
        self.uploads(20, ago_days=3, spread_days=0.1)  # outside the active hours above
        self.files(50, STATUS.QUEUED)

    def test_the_range_brackets_the_estimate(self):
        self.build([2 * MB, 4 * MB, 6 * MB, 8 * MB, 10 * MB, 12 * MB, 14 * MB, 16 * MB])
        e = self.estimate()
        lo, hi = e.range_s
        self.assertLess(lo, e.wall_s * 1.0001)
        self.assertGreater(hi, lo)
        self.assertGreater(hi, e.wall_s * 0.9999)

    def test_steady_throughput_gives_a_narrow_range(self):
        self.build([5 * MB] * 8)
        lo, hi = self.estimate().range_s
        self.assertAlmostEqual(hi / lo, 1.0, delta=0.05)

    def test_too_few_active_hours_gives_no_range(self):
        self.build([5 * MB] * 3)
        self.assertIsNone(self.estimate().range_s)


class PerDay(Base):
    def test_last_five_upload_days_oldest_first(self):
        for d in range(8):  # eight days with uploads
            self.uploads(3, ago_days=7 - d + 0.5, spread_days=0.1)
        self.hours(2, ago_hours=3, running=0, paused=3600)
        e = self.estimate(online=set())
        days = [x["day"] for x in e.per_day]
        self.assertEqual(len(days), 5)
        self.assertEqual(days, sorted(days))
        self.assertEqual(e.per_day[-1]["uploaded"], 3)

    def test_days_without_uploads_are_left_out(self):
        self.uploads(3, ago_days=6.5, spread_days=0.1)
        self.uploads(3, ago_days=0.5, spread_days=0.1)
        self.assertEqual(len(self.estimate(online=set()).per_day), 2)

    def test_old_days_come_from_the_daily_totals(self):
        day = (NOW - 200 * DAY) // DAY
        with self.db.transaction() as con:
            con.execute("INSERT INTO upload_days VALUES (?, 0, 50, 5000, 40, 5, 5, 0, 1000)", (day,))
        [d] = self.estimate(online=set()).per_day
        self.assertEqual((d["day"], d["uploaded"], d["first_t"]), (day, 40, None))

    def test_a_day_split_between_totals_and_raw_rows_adds_up(self):
        day = (NOW - DAY) // DAY
        with self.db.transaction() as con:
            con.execute("INSERT INTO upload_days VALUES (?, 0, 10, 100, 10, 0, 0, 0, 1)", (day,))
        S.record(self.db, day * DAY + 100, KIND.photo, 5, S.UPLOADED, upload_ms=1000)
        [d] = self.estimate(online=set()).per_day
        self.assertEqual(d["uploaded"], 11)

    def test_today_is_marked_so_far_and_pauses_are_reported(self):
        S.record(self.db, NOW - 600, KIND.photo, 5, S.UPLOADED, upload_ms=1000)
        self.hours(3, ago_hours=1, running=0, paused=3600)
        [d] = self.estimate(online=set()).per_day
        self.assertTrue(d["so_far"])
        self.assertEqual(d["first_t"], NOW - 600)
        self.assertGreaterEqual(d["paused_s"], 3600)

    def test_uses_the_computers_own_day(self):
        self.est = S.Estimator(self.db, lambda: -8 * HOUR)
        S.record(self.db, NOW - 10, KIND.photo, 5, S.UPLOADED, upload_ms=1)
        [d] = self.estimate(online=set()).per_day
        self.assertEqual(d["day"], (NOW - 10 - 8 * HOUR) // DAY)


class Clock(Base):
    def rows(self):
        return {r[0]: tuple(r[1:]) for r in self.db.con.execute("SELECT * FROM activity_hours")}

    def test_seconds_go_to_the_state_that_was_in_force(self):
        c = S.ActivityClock(self.db)
        c.tick(NOW, S.RUNNING)
        c.tick(NOW + 30, S.IDLE)
        c.tick(NOW + 60, S.PAUSED)
        c.close(NOW + 90)
        # running, idle, paused, allowance, shared, off
        self.assertEqual(self.rows()[NOW // 3600], (30, 30, 30, 0, 0, 0))

    def test_a_stretch_across_the_hour_is_split(self):
        c = S.ActivityClock(self.db)
        c.tick(NOW + 3600 - 40, S.RUNNING)
        c.tick(NOW + 3600 - 10, S.RUNNING)
        c.tick(NOW + 3600 + 20, S.RUNNING)
        c.close(NOW + 3600 + 20)
        r = self.rows()
        self.assertEqual(r[NOW // 3600][0], 40)  # -40 to -10, and -10 to the hour
        self.assertEqual(r[NOW // 3600 + 1][0], 20)

    def test_a_gap_is_off_time(self):
        c = S.ActivityClock(self.db)
        c.tick(NOW, S.RUNNING)
        c.tick(NOW + 30, S.RUNNING)
        c.tick(NOW + 2 * HOUR + 30, S.RUNNING)  # asleep for two hours
        c.close(NOW + 2 * HOUR + 60)
        r = self.rows()
        off = sum(v[5] for v in r.values())
        self.assertEqual(off, 2 * HOUR)
        self.assertTrue(all(sum(v) <= 3600 for v in r.values()))

    def test_the_time_the_app_was_closed_is_booked_after_a_restart(self):
        c = S.ActivityClock(self.db)
        c.tick(NOW, S.RUNNING)
        c.tick(NOW + 30, S.RUNNING)
        c.close(NOW + 30)
        c2 = S.ActivityClock(self.db)
        c2.tick(NOW + 30 + 3 * HOUR, S.RUNNING)
        c2.close(NOW + 30 + 3 * HOUR)
        self.assertEqual(sum(v[5] for v in self.rows().values()), 3 * HOUR)

    def test_a_quick_restart_is_not_off_time(self):
        c = S.ActivityClock(self.db)
        c.tick(NOW, S.RUNNING)
        c.close(NOW + 10)
        c2 = S.ActivityClock(self.db)
        c2.tick(NOW + 60, S.RUNNING)
        c2.close(NOW + 60)
        self.assertEqual(sum(v[5] for v in self.rows().values()), 0)

    def test_it_writes_every_five_minutes_not_every_tick(self):
        c = S.ActivityClock(self.db)
        for i in range(0, 290, 30):
            c.tick(NOW + i, S.RUNNING)
        self.assertEqual(self.rows(), {})  # nothing written yet
        c.tick(NOW + 300, S.RUNNING)
        self.assertEqual(self.rows()[NOW // 3600][0], 300)

    def test_a_crash_loses_at_most_the_unflushed_stretch(self):
        c = S.ActivityClock(self.db)
        for i in range(0, 601, 30):
            c.tick(NOW + i, S.RUNNING)
        saved = self.rows()[NOW // 3600][0]
        self.assertGreaterEqual(saved, 600 - S.FLUSH_S)  # no close(): the process just died

    def test_the_clock_going_back_books_nothing(self):
        c = S.ActivityClock(self.db)
        c.tick(NOW + 1000, S.RUNNING)
        c.tick(NOW + 500, S.RUNNING)
        c.close(NOW + 530)
        self.assertLessEqual(sum(self.rows()[NOW // 3600]), 30)

    def test_an_unknown_state_is_refused(self):
        with self.assertRaises(ValueError):
            S.ActivityClock(self.db).tick(NOW, "sleeping")

    def test_the_estimate_reads_what_the_clock_wrote(self):
        c = S.ActivityClock(self.db)
        for i in range(0, 3601, 30):
            c.tick(NOW - 2 * HOUR + i, S.RUNNING)
        c.close(NOW - HOUR)
        self.uploads(25, ago_days=0.1, spread_days=0.05)
        self.files(5)
        e = self.estimate()
        self.assertAlmostEqual(e.duty, 1.0)
        self.assertEqual(e.state, S.READY)


@unittest.skipUnless(SLOW, "full-scale timing runs with FLICKRSYNC_SLOW_TESTS=1")
class FullScale(unittest.TestCase):
    def test_answers_quickly_on_a_full_database(self):
        import dbfill
        with tempfile.TemporaryDirectory() as tmp:
            db = D.Database(Path(tmp) / "data")
            try:
                dbfill.fill(db)
                with db.transaction() as con:
                    con.execute("UPDATE files SET status = ? WHERE id % 2 = 0", (STATUS.QUEUED,))
                folders = {r[0] for r in db.con.execute("SELECT id FROM folders")}
                t = time.perf_counter()
                S.Estimator(db).estimate(dbfill.NOW, folders)
                took = time.perf_counter() - t
            finally:
                db.close()
        self.assertLess(took, 1.0, f"the estimate took {took:.2f} s")


if __name__ == "__main__":
    unittest.main()
