"""Efficiency batch A (decision #77): other-apps read gates and chunked applies, remembered HEAD sizes,
wake-up staggering and logging."""
import json
import logging
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support  # noqa: F401
from cedarwoodcommon import files
from flickrsync import db as D
from flickrsync import log as flog
from flickrsync import matcher as M
from flickrsync import otherapps as O
from flickrsync.engine import GROUP_OFFSET_S, STAGGER_S, WAKE_GAP_S, Engine, Job
from test_localapps import MTIME, NOW, VOL, Base as LocalBase
from test_matcher import NOW as MNOW, Base as MatcherBase, photo
from test_otherapps import Base as RemoteBase, deleted

ST = D.STATUS


class RemoteGates(RemoteBase):
    def setUp(self):
        super().setUp()
        self.opened = []
        real = files.iter_jsonl

        def counting(path, *a, **k):
            self.opened.append(Path(path).name)
            return real(path, *a, **k)
        patcher = mock.patch("cedarwoodcommon.files.iter_jsonl", counting)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_an_unchanged_file_is_not_opened_and_nothing_is_written(self):
        self.put(10)
        f = self.app()
        self.lines(f, "deleted.jsonl", deleted(10))
        self.apps.poll(NOW)
        self.assertEqual(self.opened, ["deleted.jsonl"])
        writes = []
        real = self.db.set_state
        with mock.patch.object(self.db, "set_state", lambda k, v: (writes.append(k), real(k, v))):
            self.apps.poll(NOW + O.POLL_INTERVAL)
            self.apps.poll(NOW + 2 * O.POLL_INTERVAL)
        self.assertEqual(self.opened, ["deleted.jsonl"])  # still only the first time
        self.assertEqual(writes, [])
        self.assertEqual(self.apps.reports()[0].checked_t, NOW + 2 * O.POLL_INTERVAL)  # but "last checked" is current

    def test_a_grown_file_is_opened_and_only_the_new_lines_are_applied(self):
        self.put(10)
        self.put(11)
        f = self.app()
        self.lines(f, "deleted.jsonl", deleted(10))
        self.apps.poll(NOW)
        self.lines(f, "deleted.jsonl", deleted(11))
        (report,) = self.apps.poll(NOW + O.POLL_INTERVAL)
        self.assertEqual((self.opened, report.deleted), (["deleted.jsonl"] * 2, 2))
        self.assertEqual(self.ids("tombstones"), [10, 11])

    def test_a_replaced_file_is_read_again_from_the_start(self):
        for i in (1, 2, 3, 4, 5, 6):
            self.put(i)
        f = self.app()
        self.lines(f, "deleted.jsonl", deleted(1), deleted(2))
        self.apps.poll(NOW)
        (f / "deleted.jsonl").unlink()  # an app rewrote its file: different lines, and longer
        self.lines(f, "deleted.jsonl", deleted(3, reason="duplicate"), deleted(4), deleted(5), deleted(6))
        self.apps.poll(NOW + O.POLL_INTERVAL)
        self.assertEqual(self.ids("tombstones"), [1, 2, 3, 4, 5, 6])

    def test_a_plain_month_file_that_is_gzipped_keeps_its_position(self):
        self.put(1)
        self.put(2)
        f = self.app()
        self.lines(f, "deleted-2026-01.jsonl", deleted(1))
        self.apps.poll(NOW)
        plain = f / "deleted-2026-01.jsonl"
        with open(plain, "ab") as fh:
            fh.write(json.dumps(deleted(2)).encode() + b"\n")
        files.gzip_file(plain)
        (report,) = self.apps.poll(NOW + O.POLL_INTERVAL)
        self.assertEqual((report.deleted, self.ids("tombstones")), (2, [1, 2]))

    def test_positions_of_files_that_are_gone_are_dropped(self):
        self.put(1)
        f = self.app()
        self.lines(f, "deleted-2026-01.jsonl", deleted(1))
        self.apps.poll(NOW)
        self.assertIn("Organizer/deleted-2026-01.jsonl", json.loads(self.db.get_state(O.POSITIONS_KEY)))
        (f / "deleted-2026-01.jsonl").unlink()
        self.apps.poll(NOW + O.POLL_INTERVAL)
        self.assertEqual(json.loads(self.db.get_state(O.POSITIONS_KEY)), {})

    def test_an_app_that_is_away_keeps_its_positions(self):
        self.put(1)
        f = self.app()
        self.lines(f, "deleted.jsonl", deleted(1))
        self.apps.poll(NOW)
        (f / "app.json").unlink()  # its folder is half there (Drive is still syncing)
        self.apps.poll(NOW + O.POLL_INTERVAL)
        self.assertIn("Organizer/deleted.jsonl", json.loads(self.db.get_state(O.POSITIONS_KEY)))

    def test_big_files_are_applied_in_chunks_of_one_transaction(self):
        n = 2 * O.CHUNK + 100
        with self.db.transaction():
            for i in range(n):
                self.put(1000 + i)
        f = self.app()
        self.lines(f, "deleted.jsonl", *[deleted(1000 + i) for i in range(n)])
        commits = []
        self.db.con.set_trace_callback(lambda sql: commits.append(sql) if sql.strip().upper() == "COMMIT" else None)
        (report,) = self.apps.poll(NOW)
        self.db.con.set_trace_callback(None)
        self.assertEqual(report.deleted, n)
        self.assertEqual(len(self.ids("tombstones")), n)
        self.assertLessEqual(len(commits), 3 + 1 + 1)  # three chunks, then the saved state


class LocalGates(LocalBase):
    def setUp(self):
        super().setUp()
        self.lookups = []
        real = self.vols

        def counting(path):
            self.lookups.append(path)
            return real(path)
        self.apps = O.LocalApps(self.db, self.local, counting)
        self.addCleanup(self.apps.close)

    def moved_files(self, n, src="Library/2023", dst="Library/2024"):
        for i in range(n):
            self.make(f"{src}/f{i}.jpg")
        self.scan()
        for i in range(n):
            self.settle(f"f{i}.jpg")
            self.make(f"{dst}/f{i}.jpg")
            (self.drive / Path(*src.split("/")) / f"f{i}.jpg").unlink()
        return [self.move_line(f"{src}/f{i}.jpg", f"{dst}/f{i}.jpg") for i in range(n)]

    def test_the_local_exchange_is_read_every_15_minutes(self):
        self.assertEqual(O.LOCAL_POLL_INTERVAL, 15 * 60)

    def test_no_drive_is_looked_up_while_nothing_needs_applying(self):
        f = self.app()
        self.apps.poll(NOW)
        self.lines(f, "moved.jsonl")  # an empty file
        open(f / "deleted-local.jsonl", "ab").close()
        self.apps.poll(NOW + O.LOCAL_POLL_INTERVAL)
        self.assertEqual(self.lookups, [])
        self.lines(f, "moved.jsonl", self.move_line("Library/a.jpg", "Library/b.jpg"))
        self.apps.poll(NOW + 2 * O.LOCAL_POLL_INTERVAL)
        self.assertEqual(len(self.lookups), 1)  # one folder, looked up once for the whole poll

    def test_an_unchanged_file_is_not_opened_again(self):
        f = self.app()
        self.lines(f, "moved.jsonl", self.move_line("Library/a.jpg", "Library/b.jpg"))
        opened = []
        real = files.iter_jsonl
        with mock.patch("cedarwoodcommon.files.iter_jsonl", lambda p, *a, **k: (opened.append(p), real(p, *a, **k))[1]):
            self.apps.poll(NOW)
            self.apps.poll(NOW + O.LOCAL_POLL_INTERVAL)
        self.assertEqual(len(opened), 1)

    def test_a_busy_destination_folder_is_listed_once_instead_of_checking_each_file(self):
        n = O.DIR_LIST_MIN + 5
        lines = self.moved_files(n)
        f = self.app()
        self.lines(f, "moved.jsonl", *lines)
        stats = []
        real_stat = os.stat
        scandirs = []
        real_scandir = os.scandir

        def stat(path, *a, **k):
            if "2024" in str(path):
                stats.append(path)
            return real_stat(path, *a, **k)

        def scandir(path=".", *a, **k):
            scandirs.append(str(path))
            return real_scandir(path, *a, **k)
        with mock.patch("os.stat", stat), mock.patch("os.scandir", scandir):
            (report,) = self.apps.poll(NOW)
        self.assertEqual(report.moved, n)
        self.assertEqual(stats, [])  # no per-file stat in the destination folder
        self.assertEqual([p for p in scandirs if p.endswith("2024")], [str(self.drive / "Library" / "2024")])

    def test_a_few_moves_are_checked_one_by_one(self):
        lines = self.moved_files(3)
        f = self.app()
        self.lines(f, "moved.jsonl", *lines)
        scandirs = []
        real_scandir = os.scandir
        with mock.patch("os.scandir", lambda p=".", *a, **k: (scandirs.append(str(p)), real_scandir(p, *a, **k))[1]):
            (report,) = self.apps.poll(NOW)
        self.assertEqual(report.moved, 3)
        self.assertFalse([p for p in scandirs if p.endswith("2024")])

    def test_a_sleeping_drive_makes_its_lines_wait_and_the_ones_after_them(self):
        lines = self.moved_files(2)
        f = self.app()
        self.lines(f, "moved.jsonl", *lines)
        awake = [False]
        self.apps = O.LocalApps(self.db, self.local, self.vols, allowed=lambda path: awake[0])
        self.addCleanup(self.apps.close)
        (report,) = self.apps.poll(NOW)
        self.assertEqual((report.moved, [r[1] for r in self.row("f0.jpg")]), (0, ["2023"]))
        awake[0] = True
        (report,) = self.apps.poll(NOW + O.LOCAL_POLL_INTERVAL)  # not "unchanged": the first look was cut short
        self.assertEqual((report.moved, [r[1] for r in self.row("f0.jpg")]), (2, ["2024"]))

    def test_the_state_is_not_written_when_nothing_changed(self):
        f = self.app()
        self.lines(f, "moved.jsonl", self.move_line("Library/a.jpg", "Library/b.jpg"))
        self.apps.poll(NOW)
        writes = []
        real = self.db.set_state
        with mock.patch.object(self.db, "set_state", lambda k, v: (writes.append(k), real(k, v))):
            self.apps.poll(NOW + O.LOCAL_POLL_INTERVAL)
        self.assertEqual(writes, [])


class RememberedSizes(MatcherBase):
    URL = "https://live.staticflickr.com/srv/77_sec_o.jpg"

    def test_a_looked_up_size_is_remembered_across_passes(self):
        self.flickr(77, title="Holiday")
        self.make("IMG_0001.jpg", photo())
        self.sizes[self.URL] = (self.root / "IMG_0001.jpg").stat().st_size
        self.check()
        self.assertEqual(self.head_calls, [self.URL])
        self.assertEqual(self.con.execute("SELECT id, size FROM head_sizes").fetchall()[0][0], 77)
        self.con.execute("UPDATE files SET status = ?, reason = NULL, flickr_id = NULL", (ST.PENDING,))
        self.m.check_pending(MNOW)
        self.assertEqual(self.head_calls, [self.URL])  # no second HEAD
        self.assertEqual(self.row("IMG_0001.jpg")[0], ST.SKIPPED)

    def test_a_missing_original_is_not_remembered(self):
        self.flickr(77, title="Holiday")
        self.make("IMG_0001.jpg", photo())
        self.check()  # the lookup answers "not there"
        self.assertEqual(self.con.execute("SELECT count(*) FROM head_sizes").fetchone()[0], 0)

    def test_the_table_keeps_only_the_newest_rows(self):
        with mock.patch.object(M, "HEAD_SIZES_MAX", 5), mock.patch.object(M, "HEAD_PRUNE_EVERY", 1):
            for i in range(9):
                self.m._remember_size(100 + i, 10, 1000 + i)
        ids = [r[0] for r in self.con.execute("SELECT id FROM head_sizes ORDER BY id")]
        self.assertEqual(ids, [104, 105, 106, 107, 108])


class Clock:
    def __init__(self, t=1000):
        self.t = t

    def __call__(self):
        return self.t


class WakeUp(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.engine = Engine(clock=self.clock, workers=0)
        self.runs = []

    def job(self, name, group="watcher", every=100):
        return self.engine.add(group, Job(name, lambda now, n=name: self.runs.append((n, now)), every))

    def test_jobs_that_became_due_in_a_long_sleep_start_a_few_seconds_apart(self):
        for n in "abc":
            self.job(n, every=900)
        self.assertEqual(self.engine.tick("watcher"), ["a", "b", "c"])
        self.clock.t += 8 * 3600  # the lid was closed
        self.assertEqual(self.engine.tick("watcher"), ["a"])
        self.assertEqual(self.engine.tick("watcher"), [])
        self.clock.t += STAGGER_S
        self.assertEqual(self.engine.tick("watcher"), ["b"])
        self.clock.t += STAGGER_S
        self.assertEqual(self.engine.tick("watcher"), ["c"])
        self.clock.t += 8 * 3600 // 8
        self.assertEqual(len(self.runs), 6)  # each ran once after the sleep, not once per missed interval

    def test_each_group_starts_a_little_after_the_one_before(self):
        self.job("a", "watcher")
        self.job("b", "shared")
        self.engine.tick("watcher"), self.engine.tick("shared")
        self.clock.t += 3600
        self.assertEqual(self.engine.tick("watcher"), ["a"])
        self.assertEqual(self.engine.tick("shared"), [])
        self.clock.t += 2 * GROUP_OFFSET_S
        self.assertEqual(self.engine.tick("shared"), ["b"])

    def test_a_normal_gap_changes_nothing(self):
        self.job("a", every=100)
        self.job("b", every=100)
        self.engine.tick("watcher")
        self.clock.t += WAKE_GAP_S - 1
        self.assertEqual(self.engine.tick("watcher"), ["a", "b"])

    def test_a_long_job_is_not_mistaken_for_sleep(self):
        def slow(now):
            self.clock.t += 600
        self.engine.add("watcher", Job("slow", slow, 30))
        self.job("b", every=30)
        self.engine.tick("watcher")
        self.clock.t += 30
        self.assertEqual(self.engine.tick("watcher"), ["slow", "b"])

    def test_a_clock_set_back_never_leaves_a_job_waiting_longer_than_its_interval(self):
        self.job("a", every=100)
        self.engine.tick("watcher")  # next at 1100
        self.clock.t = 500
        self.assertEqual(self.engine.tick("watcher"), [])
        self.clock.t = 600
        self.assertEqual(self.engine.tick("watcher"), ["a"])


class Logging(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.addCleanup(self.close)
        os.environ.pop("FLICKRSYNC_DEBUG", None)

    def close(self):
        logger = logging.getLogger(flog.LOG_NAME)
        for h in list(logger.handlers):
            if getattr(h, flog._HANDLER_TAG, False):
                logger.removeHandler(h)
                h.close()
        os.environ.pop("FLICKRSYNC_DEBUG", None)

    def test_info_by_default_and_debug_on_request(self):
        logger = flog.setup(self.dir)
        self.assertEqual(logger.level, logging.INFO)
        logger = flog.setup(self.dir, debug=True)
        self.assertEqual(logger.level, logging.DEBUG)
        os.environ["FLICKRSYNC_DEBUG"] = "1"
        self.assertEqual(flog.setup(self.dir).level, logging.DEBUG)

    def test_calling_setup_again_does_not_add_a_second_handler(self):
        flog.setup(self.dir)
        flog.setup(self.dir)
        tagged = [h for h in logging.getLogger(flog.LOG_NAME).handlers if getattr(h, flog._HANDLER_TAG, False)]
        self.assertEqual(len(tagged), 1)

    def test_the_file_rotates_at_5_files_of_5_mb_in_the_data_folder(self):
        flog.setup(self.dir)
        (handler,) = [h for h in logging.getLogger(flog.LOG_NAME).handlers if getattr(h, flog._HANDLER_TAG, False)]
        self.assertEqual((handler.maxBytes, handler.backupCount), (5 << 20, 4))
        # resolve both: Windows short and long names, and macOS /var and /private/var, name the same file
        self.assertEqual(Path(handler.baseFilename).resolve(), (self.dir / "flickrsync.log").resolve())

    def test_debug_lines_are_not_written_at_info_and_nothing_is_written_before_setup(self):
        flog.get("x").info("before set-up")  # no handler yet: dropped quietly
        flog.setup(self.dir)
        log = flog.get("test")
        for i in range(10_000):
            log.debug("a detailed line %d", i)
        self.assertFalse((self.dir / "flickrsync.log").exists())  # the file isn't even created
        log.info("one real line")
        for h in logging.getLogger(flog.LOG_NAME).handlers:
            h.flush()
        text = (self.dir / "flickrsync.log").read_text("utf-8")
        self.assertIn("one real line", text)
        self.assertNotIn("a detailed line", text)


if __name__ == "__main__":
    unittest.main()
