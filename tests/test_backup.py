"""flickrsync.backup: consistent copies, verification, thinning, skipping, power, test restore (decision #79)."""
import json
import os
import shutil
import sqlite3
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path

import support  # noqa: F401
from flickrsync import backup as B
from flickrsync import db as D

T0 = 1_800_000_000  # a Wednesday-ish UTC time; only differences matter
HOUR, DAY = 3600, 86400
ME = "aaaaaa"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name) / "data"
        self.db = D.Database(self.data)
        self.addCleanup(self.db.close)
        (self.data / "settings.json").write_text('{"v":1}\n')
        (self.data / "identity.json").write_text('{"v":1,"id":"aaaaaa"}\n')
        (self.data / "login.json").write_text('{"v":1,"token":"secret"}\n')
        self.cfg = {"backup_hours": 4, "backup_cap_mb": 2048}
        self.events = []
        self.b = B.Backups(self.data, ME, self.cfg.__getitem__,
                           on_event=lambda t, lvl, text: self.events.append(text))
        self.addCleanup(self.b.close)

    def write(self, n=1, name="x"):
        with self.db.transaction() as con:
            for i in range(n):
                con.execute("INSERT INTO state (key, value) VALUES (?, ?) ON CONFLICT (key) DO UPDATE "
                            "SET value = excluded.value", (f"{name}{i}", str(time.time())))

    def zips(self):
        return sorted(p.name for p in (self.data / "backups").glob("flickrsync-backup-*.zip"))

    def members(self, name):
        with zipfile.ZipFile(self.data / "backups" / name) as z:
            return sorted(z.namelist())


class Making(Base):
    def test_a_backup_holds_the_databases_and_settings_and_checks_out(self):
        self.write(5)
        r = self.b.backup(T0, "manual")
        self.assertEqual((r.status, r.why), ("backed_up", "manual"))
        self.assertEqual(self.members(r.name),
                         ["backup.json", "catalog.db", "identity.json", "login.json", "settings.json", "state.db"])
        v = B.verify_zip(self.data / "backups" / r.name, self.data / "backups")
        self.assertEqual(v.inner["computer"], ME)
        self.assertGreaterEqual(v.inner["tables"]["state.db"]["state"], 5)
        self.assertEqual(v.inner["formats"]["state.db"]["user_version"], D.STATE_VERSION)

    def test_nothing_temporary_is_left_and_nothing_is_written_outside_backups(self):
        before = {p.name for p in self.data.iterdir()}
        self.b.backup(T0, "manual")
        after = {p.name for p in self.data.iterdir()}
        self.assertEqual(after - before, {"backups"})
        left = [p.name for p in (self.data / "backups").iterdir()]
        self.assertEqual(sorted(left), sorted(self.zips() + ["manifest.json"]))

    def test_the_copy_is_consistent_while_another_thread_writes(self):
        stop = threading.Event()
        count = [0]

        def writer():
            db = D.Database(self.data)
            try:
                while not stop.is_set():
                    with db.transaction() as con:
                        con.execute("INSERT OR REPLACE INTO state (key, value) VALUES (?, ?)",
                                    (f"w{count[0] % 50}", "x" * 200))
                    count[0] += 1
            finally:
                db.close()

        t = threading.Thread(target=writer)
        t.start()
        try:
            time.sleep(0.2)
            for i in range(3):
                self.assertEqual(self.b.backup(T0 + i * 60, "manual").status, "backed_up")
        finally:
            stop.set()
            t.join(10)
        self.assertGreater(count[0], 0)

    def test_catalog_is_in_the_first_backup_of_a_day_only_and_old_ones_are_slimmed(self):
        names = []
        for i in range(4):
            self.write(1, name=f"k{i}")
            names.append(self.b.backup(T0 + i * HOUR, "scheduled").name)
        self.assertEqual([("catalog.db" in self.members(n)) for n in names], [True, False, False, False])
        # next day: a new daily backup with the catalog; two days later the third day's
        later = []
        for d in (1, 2, 3):
            self.write(1, name=f"d{d}")
            later.append(self.b.backup(T0 + d * DAY, "scheduled").name)
        flags = {n: ("catalog.db" in self.members(n)) for n in self.zips()}
        with_catalog = [n for n, f in flags.items() if f]
        self.assertEqual(len(with_catalog), B.KEEP_WITH_CATALOG)
        self.assertEqual(sorted(with_catalog), sorted(later[-2:]))
        for n in self.zips():  # every one still checks out after slimming
            B.verify_zip(self.data / "backups" / n, self.data / "backups")

    def test_backup_json_counts_must_match(self):
        r = self.b.backup(T0, "manual")
        path = self.data / "backups" / r.name
        bad = path.with_name("tampered.zip")
        with zipfile.ZipFile(path) as src, zipfile.ZipFile(bad, "w") as dst:
            for item in src.infolist():
                data = src.read(item.filename)
                if item.filename == B.INNER:
                    inner = json.loads(data)
                    inner["tables"]["state.db"]["state"] += 1
                    data = json.dumps(inner).encode()
                dst.writestr(item.filename, data)
        with self.assertRaises(B.BackupError):
            B.verify_zip(bad, self.data / "backups")

    def test_a_damaged_zip_is_refused(self):
        r = self.b.backup(T0, "manual")
        path = self.data / "backups" / r.name
        raw = bytearray(path.read_bytes())
        raw[len(raw) // 2] ^= 0xFF
        path.write_bytes(bytes(raw))
        with self.assertRaises(B.BackupError):
            B.verify_zip(path, self.data / "backups")


class SameMinute(Base):
    def test_two_backups_in_one_minute_keep_both(self):
        first = self.b.backup(T0, "manual")
        self.write(1)
        second = self.b.backup(T0 + 5, "update")
        self.assertEqual((first.status, second.status), ("backed_up", "backed_up"))
        self.assertNotEqual(first.name, second.name)
        self.assertEqual(len(self.zips()), 2)
        self.assertEqual(len(self.b.backups()), 2)


class Failing(Base):
    def test_a_backup_that_fails_its_check_is_deleted_and_tried_again(self):
        real = B.copy_database
        calls = []

        def flaky(src, dst):
            calls.append(src.name)
            real(src, dst)
            if len(calls) == 1:  # the first attempt's copy of state.db is damaged
                with open(dst, "r+b") as f:
                    f.seek(0)
                    f.write(b"garbage-garbage!")
        B.copy_database = flaky
        self.addCleanup(setattr, B, "copy_database", real)
        r = self.b.backup(T0, "manual")
        self.assertEqual(r.status, "backed_up")
        self.assertEqual(len(self.zips()), 1)
        self.assertGreaterEqual(len(calls), 2)

    def test_two_failed_runs_in_a_row_become_a_problem_and_retry_later(self):
        real = B.copy_database

        def broken(src, dst):
            raise sqlite3.OperationalError("disk I/O error")
        B.copy_database = broken
        self.addCleanup(setattr, B, "copy_database", real)
        self.assertEqual(self.b.backup(T0, "manual").status, "failed")
        self.assertEqual(self.zips(), [])
        self.assertIsNone(self.b.problem())
        self.assertFalse(self.b.due(T0 + 60))  # waits before trying again
        self.assertTrue(self.b.due(T0 + B.RETRY_AFTER_FAIL_S))
        self.assertEqual(self.b.backup(T0 + B.RETRY_AFTER_FAIL_S, "manual").status, "failed")
        self.assertIn("2 backups failed", self.b.problem())
        B.copy_database = real
        self.assertEqual(self.b.backup(T0 + 2 * B.RETRY_AFTER_FAIL_S, "manual").status, "backed_up")
        self.assertIsNone(self.b.problem())

    def test_temporary_leftovers_are_cleaned_at_start_but_backups_are_not(self):
        self.b.backup(T0, "manual")
        folder = self.data / "backups"
        (folder / "~flickrsync-backup-aaaaaa-20260101-0000.zip.1234.tmp").write_bytes(b"half")
        (folder / "~work-abcd").mkdir()
        (folder / "~work-abcd" / "state.db").write_bytes(b"x")
        self.assertEqual(self.b.clean_temp(), 2)
        self.assertEqual(len(self.zips()), 1)
        self.assertFalse(any(p.name.startswith("~") for p in folder.iterdir()))


class Skipping(Base):
    def test_nothing_changed_means_no_scheduled_or_shutdown_backup(self):
        self.write(3)
        self.assertEqual(self.b.backup(T0, "scheduled").status, "backed_up")
        self.assertEqual(self.b.backup(T0 + 5 * HOUR, "scheduled").why, "no changes")
        self.assertEqual(self.b.backup(T0 + 5 * HOUR, "shutdown").status, "skipped")
        self.assertEqual(len(self.zips()), 1)
        self.assertTrue(any("skipped, no changes" in e for e in self.events))

    def test_a_write_from_any_thread_counts_as_a_change(self):
        self.write(3)
        self.b.backup(T0, "scheduled")
        result = []
        t = threading.Thread(target=lambda: (self.write(1, "other"), self.db.close_thread()))
        t.start()
        t.join()
        self.assertTrue(self.b.changed())
        self.assertEqual(self.b.backup(T0 + 5 * HOUR, "scheduled").status, "backed_up")
        self.assertFalse(self.b.changed())

    def test_a_changed_settings_file_counts_as_a_change(self):
        self.b.backup(T0, "scheduled")
        self.assertFalse(self.b.changed())
        p = self.data / "settings.json"
        p.write_text('{"v":1,"x":1}\n')
        os.utime(p, ns=(time.time_ns() + 10**9, time.time_ns() + 10**9))
        self.assertTrue(self.b.changed())

    def test_update_import_restore_and_manual_backups_are_never_skipped(self):
        self.b.backup(T0, "scheduled")
        for i, reason in enumerate(("update", "import", "restore", "manual")):
            self.assertEqual(self.b.backup(T0 + 60 * (i + 1), reason).status, "backed_up", reason)

    def test_after_a_restart_the_first_backup_is_made(self):
        self.write(1)
        self.b.backup(T0, "scheduled")
        again = B.Backups(self.data, ME, self.cfg.__getitem__)
        self.addCleanup(again.close)
        self.assertTrue(again.changed())


class Schedule(Base):
    def power(self, on_power):
        asked = []

        def ok(since):
            asked.append(since)
            return True if on_power else (since is not None and self.now - since >= B.OVERDUE_S)
        ok.asked = asked
        return ok

    def test_due_after_the_interval(self):
        self.assertTrue(self.b.due(T0))
        self.b.backup(T0, "scheduled")
        self.assertFalse(self.b.due(T0 + 4 * HOUR - 1))
        self.assertTrue(self.b.due(T0 + 4 * HOUR))
        self.cfg["backup_hours"] = 12
        self.assertFalse(self.b.due(T0 + 4 * HOUR))
        self.assertEqual(self.b.next_due(), T0 + 12 * HOUR)

    def test_a_clock_set_back_makes_one_due(self):
        self.b.backup(T0, "scheduled")
        self.assertTrue(self.b.due(T0 - 5 * HOUR))

    def test_on_battery_it_waits_until_the_last_good_backup_is_over_six_hours_old(self):
        self.write(1)
        self.b.backup(T0, "scheduled")
        self.write(1, "more")
        gate = self.power(False)
        self.now = T0 + 5 * HOUR
        self.assertEqual(self.b.run_scheduled(self.now, gate).status, "held")
        self.cfg["backup_hours"] = 1
        self.now = T0 + 6 * HOUR
        self.assertEqual(self.b.run_scheduled(self.now, gate).status, "backed_up")

    def test_on_power_a_scheduled_backup_runs(self):
        self.now = T0
        self.assertEqual(self.b.run_scheduled(T0, self.power(True)).status, "backed_up")
        self.assertEqual(self.b.run_scheduled(T0 + 60, self.power(True)).why, "not due")

    def test_with_no_backup_at_all_battery_does_not_hold_it(self):
        self.now = T0
        gate = self.power(False)
        self.assertEqual(self.b.run_scheduled(T0, gate).status, "backed_up")
        self.assertEqual(gate.asked, [0])


class Thinning(Base):
    def make(self, days, per_day):
        """One real backup, copied under a name for every time asked for (a real backup is ~0.3 s each)."""
        real = self.b.backup(T0, "manual")
        folder = self.data / "backups"
        src = folder / real.name
        m = self.b._manifest()
        entry = m["backups"].pop(real.name)
        src.rename(folder / "template.bin")
        for d in range(days):
            for k in range(per_day):
                t = T0 + d * DAY + k * 4 * HOUR
                name = f"flickrsync-backup-{ME}-{B._stamp(t)}.zip"
                shutil.copy(folder / "template.bin", folder / name)
                m["backups"][name] = dict(entry, t=t)
        (folder / "template.bin").unlink()
        self.b._save_manifest(m)

    def test_a_pinned_backup_survives_retention(self):
        self.make(days=40, per_day=3)
        oldest = min(self.b.backups(), key=lambda i: i.t)
        self.b.pin([oldest.name])
        removed = self.b.apply_retention(T0 + 40 * DAY)
        self.assertNotIn(oldest.name, removed)
        self.assertTrue(oldest.path.exists())
        self.b.pin(())
        self.assertIn(oldest.name, self.b.apply_retention(T0 + 40 * DAY))

    def test_eight_recent_seven_daily_four_weekly(self):
        self.make(days=40, per_day=3)
        times = sorted((i.t for i in self.b.backups()), reverse=True)
        self.assertEqual(len(times), 120)
        want = set(times[:8])
        days, weeks = [], []
        for t in times:
            d = t // DAY
            if d not in days:
                days.append(d)
                if len(days) <= 7:
                    want.add(t)
            if d // 7 not in weeks:
                weeks.append(d // 7)
                if len(weeks) <= 4:
                    want.add(t)
        removed = self.b.apply_retention(T0 + 40 * DAY)
        self.assertEqual({i.t for i in self.b.backups()}, want)
        self.assertEqual(len(removed), 120 - len(want))
        self.assertEqual(len(self.zips()), len(want))
        self.assertLessEqual(len(want), 8 + 7 + 4)
        self.assertGreater(len(want), 8)

    def test_the_two_newest_survive_a_tiny_cap(self):
        self.make(days=3, per_day=2)
        self.cfg["backup_cap_mb"] = 0
        self.b.apply_retention(T0 + 4 * DAY)
        self.assertEqual(len(self.b.backups()), B.PROTECT_NEWEST)
        for i in self.b.backups():
            B.verify_zip(i.path, self.data / "backups")

    def test_files_that_are_not_ours_are_never_removed(self):
        self.make(days=30, per_day=1)
        folder = self.data / "backups"
        theirs = [folder / "flickrsync-backup-bbbbbb-20200101-0000.zip", folder / "notes.txt",
                  folder / "flickrsync-backup-aaaaaa-nonsense.zip"]
        for p in theirs:
            p.write_bytes(b"mine")
        self.cfg["backup_cap_mb"] = 0
        self.b.apply_retention(T0 + 31 * DAY)
        for p in theirs:
            self.assertTrue(p.exists(), p.name)

    def test_an_unlisted_valid_backup_is_adopted_and_a_damaged_one_left_alone(self):
        r = self.b.backup(T0, "manual")
        folder = self.data / "backups"
        copy = folder / "flickrsync-backup-aaaaaa-20260101-0000.zip"
        shutil.copy(folder / r.name, copy)
        junk = folder / "flickrsync-backup-aaaaaa-20260102-0000.zip"
        junk.write_bytes(b"not a zip")
        (folder / B.MANIFEST).unlink()
        names = [i.name for i in self.b.backups()]
        self.assertIn(copy.name, names)
        self.assertNotIn(junk.name, names)
        self.assertTrue(junk.exists())


class Restoring(Base):
    def test_the_weekly_test_restore_passes_and_is_remembered(self):
        self.write(2)
        self.assertTrue(self.b.test_due(T0))
        self.b.backup(T0, "manual")
        self.assertTrue(self.b.test_restore(T0 + 60))
        self.assertFalse(self.b.test_due(T0 + 60 + 7 * DAY - 1))
        self.assertTrue(self.b.test_due(T0 + 60 + 7 * DAY))
        st = self.b.status(T0 + 120)
        self.assertTrue(st["test_restore"]["ok"])
        self.assertTrue(st["last"]["verified"])
        self.assertEqual(st["count"], 1)
        self.assertFalse(any(p.name.startswith("~") for p in (self.data / "backups").iterdir()))

    def test_a_damaged_backup_fails_the_test_restore_with_a_problem(self):
        r = self.b.backup(T0, "manual")
        path = self.data / "backups" / r.name
        raw = bytearray(path.read_bytes())
        raw[len(raw) // 2] ^= 0xFF
        path.write_bytes(bytes(raw))
        self.assertFalse(self.b.test_restore(T0 + 60))
        self.assertIn("test restore", self.b.problem())

    def test_no_backup_means_no_test_restore(self):
        self.assertFalse(self.b.test_restore(T0))


class BeforeMigration(Base):
    def test_a_migration_is_preceded_by_a_backup_of_the_old_format(self):
        self.write(2)
        self.db.close()
        ran = []
        seen = []

        def migrate(con, schema):
            ran.append(schema)
            seen.append(len(self.zips()))

        db2 = D.Database(self.data, before_migrate=self.b.before_migrate, state_version=D.STATE_VERSION + 1,
                         migrations={"state": {D.STATE_VERSION + 1: migrate}})
        self.addCleanup(db2.close)
        self.assertEqual(ran, ["main"])
        self.assertEqual(seen, [1])  # the backup existed before the migration ran
        info = self.b.backups()[0]
        inner = B.verify_zip(info.path, self.data / "backups").inner
        self.assertEqual(inner["reason"], "update")
        self.assertEqual(inner["formats"]["state.db"]["user_version"], D.STATE_VERSION)  # the old format
        self.assertIn("catalog.db", self.members(info.name))

    def test_no_backup_means_no_migration(self):
        self.db.close()
        real = B.copy_database
        B.copy_database = lambda s, d: (_ for _ in ()).throw(OSError("disk full"))
        self.addCleanup(setattr, B, "copy_database", real)
        ran = []
        with self.assertRaises(B.BackupError):
            D.Database(self.data, before_migrate=self.b.before_migrate, state_version=D.STATE_VERSION + 1,
                       migrations={"state": {D.STATE_VERSION + 1: lambda con, schema: ran.append(1)}})
        self.assertEqual(ran, [])


if __name__ == "__main__":
    unittest.main()
