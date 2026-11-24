"""The footprint test (PLAN.md -> *Storage* -> *Visible and checked*, decision #81).

Runs this computer's real backup code against a clock we move, with the databases growing a little every day, and
checks what is left on disk after each day:

* the data folder stays under 600 MB and holds nothing outside the Storage table;
* ``FlickrSync/backups/<computer>`` in Google Drive stays under 250 MB (this computer's whole share), and it
  holds only this computer's own copies;
* retention makes the number of backups and Drive copies stop growing, so what is true after a few months stays
  true after years;
* an unchanged library and unchanged settings cause no backup, no Drive copy and no write to Google Drive.

The everyday run is small (a few thousand rows, 40 days). With ``FLICKRSYNC_SLOW_TESTS=1`` the databases are filled
to today's scale (200,000 library items, 150,000 files; about 55 MB of databases) and the run is 70 days too, which
is past the point where every retention rule is in steady state (4 weekly Drive copies = 28 days, 4 weekly local
backups = 28 days). The parts of the Google Drive table that other modules write (the shared snapshot, ledgers,
drive indexes) are checked by their own tests (``test_snapshots``, ``test_shared``, ``test_drives``,
``test_efficiency_c``'s hidden-space model).
"""
import os
import random
import tempfile
import time
import unittest
from pathlib import Path

import support  # noqa: F401
import dbfill
from flickrsync import backup as B
from flickrsync import config as C
from flickrsync import db as D
from flickrsync import drivebackup as DB
from flickrsync import drivespace as DS
from flickrsync import footprint as FP

SLOW = bool(os.environ.get("FLICKRSYNC_SLOW_TESTS"))
HOUR, DAY = 3600, 86400
ME = "aaaaaa"
START = 20_821 * DAY + 3 * HOUR  # a Sunday, 03:00 UTC
DAYS = 70 if SLOW else 40
MB = 1 << 20


class FootprintTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / "data"
        self.drive = self.root / "Drive" / "FlickrSync"
        self.drive.mkdir(parents=True)
        self.db = D.Database(self.data)
        self.addCleanup(self.db.close)
        if SLOW:
            dbfill.fill(self.db)
        else:
            dbfill.fill(self.db, {k: max(1, v // 100) for k, v in dbfill.SCALE.items()})
        C.save_identity(self.data, C.Identity(ME, "machine", START - 1000))
        C.Settings(self.data, ME).save()
        C.save_login(self.data, C.Login("key", "secret", "tok", "toksecret", "1@N00"))
        self.cfg = {"backup_hours": 4, "backup_cap_mb": 2048, "backup_to_drive": True}
        self.local = B.Backups(self.data, ME, self.cfg.__getitem__)
        self.addCleanup(self.local.close)
        self.space = DS.DriveSpace(self.data, self.drive, ME)
        self.drv = DB.DriveBackups(self.local, self.drive, self.cfg.__getitem__, space=self.space)
        self.rng = random.Random(7)

    def a_days_work(self, day):
        """Some uploads and scans: a few hundred rows change, and the database file grows a little."""
        with self.db.transaction() as con:
            for i in range(300):
                con.execute("INSERT INTO state (key, value) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET "
                            "value = excluded.value", (f"day{day}-{i}", str(self.rng.random())))

    def tick(self, now):
        """One simulated 4-hour step: the backup job, and (when due) the weekly Drive job."""
        self.local.run_scheduled(now, lambda since: True)
        self.drv.run_scheduled(now, lambda since: True)

    def check_sizes(self, day):
        loc = FP.local(self.data)
        self.assertEqual(loc["unknown"], [], f"day {day}: something outside the Storage table was written")
        self.assertLess(loc["total"], FP.LOCAL_LIMIT, f"day {day}")
        drv = FP.drive(self.drive, ME)
        self.assertEqual(drv["unknown"], [], f"day {day}")
        self.assertLess(drv["mine"], FP.DRIVE_LIMIT_PER_COMPUTER, f"day {day}")
        return loc, drv

    def test_a_simulated_stretch_stays_inside_the_budget(self):
        counts = []
        t0 = time.time()
        for day in range(DAYS):
            self.a_days_work(day)
            for step in range(6):
                self.tick(START + day * DAY + step * 4 * HOUR)
            loc, drv = self.check_sizes(day)
            counts.append((len(self.local.backups()), len(DB.copies(self.drive, ME))))
        local_counts = [c[0] for c in counts]
        drive_counts = [c[1] for c in counts]
        # retention: 8 recent + 7 daily + 4 weekly at most (they overlap), and 4 Drive copies
        self.assertLessEqual(max(local_counts), B.KEEP_RECENT + B.KEEP_DAILY + B.KEEP_WEEKLY)
        self.assertEqual(max(drive_counts), DB.KEEP)
        self.assertEqual(local_counts[-1], local_counts[-8], "the number of local backups stopped growing")
        self.assertEqual(drive_counts[-1], DB.KEEP)
        print(f"\nfootprint after {DAYS} days ({time.time() - t0:.0f} s):")
        print(FP.format_report(loc, drv))

    def test_nothing_changing_writes_nothing(self):
        for step in range(6):
            self.tick(START + step * 4 * HOUR)
        names = {p.name for p in (self.data / "backups").glob("flickrsync-backup-*.zip")}
        copies = {c.name for c in DB.copies(self.drive, ME)}
        self.assertEqual((len(names), len(copies)), (1, 1))
        before = sorted((str(p.relative_to(self.root)), p.stat().st_mtime_ns)
                        for p in self.root.rglob("*") if p.is_file() and "Drive" in p.parts)
        for week in range(1, 6):  # five weeks with no change at all
            for step in range(42):
                self.tick(START + week * 7 * DAY + step * 4 * HOUR)
        self.assertEqual({p.name for p in (self.data / "backups").glob("flickrsync-backup-*.zip")}, names)
        self.assertEqual({c.name for c in DB.copies(self.drive, ME)}, copies)
        after = sorted((str(p.relative_to(self.root)), p.stat().st_mtime_ns)
                       for p in self.root.rglob("*") if p.is_file() and "Drive" in p.parts)
        self.assertEqual(before, after, "an unchanged computer rewrote something in Google Drive")


if __name__ == "__main__":
    unittest.main()
