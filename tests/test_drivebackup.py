"""flickrsync.drivebackup and flickrsync.drivespace: the weekly Google Drive copy, the space levels, and falling back
to the Drive copy at start-up (decision #81)."""
import errno
import json
import os
import tempfile
import time
import unittest
import zipfile
from collections import namedtuple
from pathlib import Path
from unittest import mock

import support  # noqa: F401
from cedarwoodcommon import files as F
from flickrsync import backup as B
from flickrsync import config as C
from flickrsync import db as D
from flickrsync import drivebackup as DB
from flickrsync import drivespace as DS
from flickrsync import footprint as FP
from flickrsync import recovery as R

HOUR, DAY, GB = 3600, 86400, 1 << 30
ME = "aaaaaa"
# a Sunday 03:00 UTC (1970-01-04 was a Sunday, and 20,821 days is a multiple of 7 after it)
SUN = (20_821 * DAY) + 3 * HOUR
Usage = namedtuple("Usage", "total used free")


def power(_since=None):
    return True


def refuse_drive_writes(exc):
    """Make writes into the Drive folder fail with ``exc``; everything else (the state files) works."""
    real = F.atomic_writer

    def writer(path):
        if "Drive" in Path(path).parts:
            raise exc
        return real(path)

    return mock.patch.object(F, "atomic_writer", writer)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / "data"
        self.drive = self.root / "Drive" / "FlickrSync"
        self.drive.mkdir(parents=True)
        self.db = D.Database(self.data)
        self.addCleanup(self.db.close)
        C.save_identity(self.data, C.Identity(ME, "machine", SUN - 1000))
        s = C.Settings(self.data, ME)
        s.save()
        C.save_login(self.data, C.Login("key", "secret", "tok", "toksecret", "1@N00"))
        self.cfg = {"backup_hours": 4, "backup_cap_mb": 2048, "backup_to_drive": True}
        self.events = []
        self.local = B.Backups(self.data, ME, self.cfg.__getitem__)
        self.addCleanup(self.local.close)
        self.usage = Usage(100 * GB, 20 * GB, 80 * GB)
        self.space = DS.DriveSpace(self.data, self.drive, ME, usage=lambda p: self.usage)
        self.d = DB.DriveBackups(self.local, self.drive, self.cfg.__getitem__, space=self.space,
                                 on_event=lambda t, lvl, text: self.events.append(text))

    def write(self, key="x"):
        self.db.set_state(key, str(time.time()))

    def run_week(self, t, **kw):
        return self.d.run_scheduled(t, power)


class Slots(unittest.TestCase):
    def test_slot_is_the_latest_sunday_3am(self):
        self.assertEqual(DB.slot(SUN, 0), SUN)
        self.assertEqual(DB.slot(SUN + 3 * DAY, 0), SUN)
        self.assertEqual(DB.slot(SUN - 1, 0), SUN - 7 * DAY)  # Sunday 02:59 is still last week's slot
        self.assertEqual(DB.slot(SUN + 7 * DAY - 1, 0), SUN)

    def test_slot_follows_the_local_offset(self):
        off = -8 * HOUR  # Sunday 03:00 there is 11:00 UTC
        self.assertEqual(DB.slot(SUN + 20 * HOUR, off), SUN + 8 * HOUR)
        self.assertEqual(DB.slot(SUN + 7 * HOUR, off), SUN + 8 * HOUR - 7 * DAY)


class Copy(Base):
    def test_the_copy_has_no_catalog_and_no_login_and_checks_out(self):
        self.write()
        r = self.run_week(SUN + HOUR)
        self.assertEqual((r.status, r.why), ("backed_up", "drive"), r.why)
        [c] = DB.copies(self.drive, ME)
        self.assertEqual(c.path.parent, self.drive / "backups" / ME)
        with zipfile.ZipFile(c.path) as z:
            self.assertEqual(sorted(z.namelist()), ["backup.json", "identity.json", "settings.json", "state.db"])
        v = B.verify_zip(c.path, self.root)
        self.assertNotIn("catalog.db", v.inner["tables"])
        self.assertEqual(v.inner["copy"], "drive")

    def test_nothing_is_left_behind_in_the_backups_folder(self):
        self.run_week(SUN + HOUR)
        self.assertEqual([p.name for p in (self.data / "backups").iterdir() if p.name.startswith("~")], [])
        self.assertEqual([p.name for p in (self.drive / "backups" / ME).iterdir() if p.name.startswith("~")], [])

    def test_once_a_week_not_more(self):
        self.write()
        self.assertEqual(self.run_week(SUN + HOUR).status, "backed_up")
        self.write("y")
        r = self.run_week(SUN + 2 * DAY)
        self.assertEqual((r.status, r.why), ("skipped", "not due"))
        self.assertEqual(len(DB.copies(self.drive, ME)), 1)
        self.write("z")
        self.assertEqual(self.run_week(SUN + 7 * DAY + HOUR).status, "backed_up")
        self.assertEqual(len(DB.copies(self.drive, ME)), 2)

    def test_skipped_when_nothing_changed(self):
        self.write()
        self.assertEqual(self.run_week(SUN + HOUR).status, "backed_up")
        r = self.run_week(SUN + 7 * DAY + HOUR)
        self.assertEqual((r.status, r.why), ("skipped", "no changes"))
        self.assertEqual(len(DB.copies(self.drive, ME)), 1)
        self.assertFalse(self.d.due(SUN + 7 * DAY + 2 * HOUR))  # and it isn't asked again this week
        self.assertTrue(self.d.due(SUN + 14 * DAY + HOUR))

    def test_a_deleted_copy_is_made_again(self):
        self.write()
        self.run_week(SUN + HOUR)
        os.unlink(DB.copies(self.drive, ME)[0].path)
        r = self.run_week(SUN + 7 * DAY + HOUR)
        self.assertEqual(r.status, "backed_up")

    def test_the_four_newest_are_kept_and_only_ours(self):
        mine = self.drive / "backups" / ME
        other = self.drive / "backups" / "bbbbbb"
        other.mkdir(parents=True)
        stranger = other / "flickrsync-drive-bbbbbb-20260101-0300.zip"
        stranger.write_bytes(b"x")
        note = mine
        note.mkdir(parents=True, exist_ok=True)
        (note / "notes.txt").write_text("not ours to delete")
        for week in range(6):
            self.write(f"k{week}")
            self.assertEqual(self.run_week(SUN + week * 7 * DAY + HOUR).status, "backed_up")
        got = DB.copies(self.drive, ME)
        self.assertEqual(len(got), DB.KEEP)
        self.assertEqual([c.t for c in got], sorted((c.t for c in got), reverse=True))
        self.assertTrue(stranger.exists())
        self.assertTrue((mine / "notes.txt").exists())

    def test_off_means_nothing_is_written(self):
        self.cfg["backup_to_drive"] = False
        r = self.run_week(SUN + HOUR)
        self.assertEqual(r.status, "skipped")
        self.assertEqual(DB.copies(self.drive, ME), [])
        self.assertFalse((self.drive / "backups").exists())

    def test_waits_on_battery_until_overdue(self):
        calls = []

        def battery(since):
            calls.append(since)
            return False

        r = self.d.run_scheduled(SUN + HOUR, battery)
        self.assertEqual((r.status, r.why), ("held", "waiting for power"))
        self.assertEqual(calls, [SUN])  # held since the slot, so the engine's 6-hour rule counts from Sunday 03:00
        self.assertEqual(DB.copies(self.drive, ME), [])

    def test_waits_when_the_drive_folder_is_gone(self):
        d = DB.DriveBackups(self.local, self.root / "nowhere" / "FlickrSync", self.cfg.__getitem__)
        self.assertEqual(d.run_scheduled(SUN + HOUR, power).status, "held")

    def test_the_login_token_never_reaches_drive(self):
        self.run_week(SUN + HOUR)
        for p in (self.drive / "backups" / ME).iterdir():
            with zipfile.ZipFile(p) as z:
                for n in z.namelist():
                    self.assertNotIn(b"toksecret", z.read(n))

    def test_status(self):
        self.assertEqual(self.d.status(SUN + HOUR)["count"], 0)
        self.run_week(SUN + HOUR)
        st = self.d.status(SUN + 2 * HOUR)
        self.assertEqual((st["count"], st["last"], st["failures"]), (1, SUN + HOUR, 0))
        self.assertEqual(st["next"], SUN + 7 * DAY)


class Failing(Base):
    def test_a_write_that_fails_keeps_the_local_backups_and_retries_later(self):
        self.write()
        with refuse_drive_writes(OSError(errno.EIO, "disk error")):
            r = self.run_week(SUN + HOUR)
        self.assertEqual(r.status, "failed")
        self.assertEqual(DB.copies(self.drive, ME), [])
        self.assertEqual(self.run_week(SUN + HOUR + 60).status, "skipped")  # waits an hour
        self.assertTrue(self.local.backups())  # the local backups are untouched
        self.assertEqual(self.run_week(SUN + 2 * HOUR + 1).status, "backed_up")
        self.assertEqual(self.d.status(SUN + 3 * HOUR)["failures"], 0)

    def test_a_copy_that_doesnt_match_is_removed(self):
        self.write()
        real = B._sha256
        n = {"i": 0}

        def flaky(path):
            n["i"] += 1
            return real(path) if n["i"] != 2 else "0" * 64  # the second read is the file in Drive

        with mock.patch.object(B, "_sha256", flaky):
            r = self.run_week(SUN + HOUR)
        self.assertEqual(r.status, "failed")
        self.assertEqual(DB.copies(self.drive, ME), [])

    def test_no_room_marks_google_drive_full_and_pauses_uploads(self):
        self.write()
        with refuse_drive_writes(OSError(errno.ENOSPC, "no space")):
            self.run_week(SUN + HOUR)
        self.assertEqual(self.space.level(SUN + HOUR), DS.FULL)
        self.assertTrue(self.space.blocks_uploads(SUN + HOUR))
        self.assertTrue(self.space.blocks_drive_copy(SUN + HOUR))
        self.space.write_ok(SUN + 2 * HOUR)
        self.assertEqual(self.space.level(SUN + 2 * HOUR), DS.OK)
        self.assertFalse(self.space.blocks_uploads(SUN + 2 * HOUR))


class Levels(unittest.TestCase):
    def test_the_levels(self):
        f = DS.level_for
        self.assertEqual(f(100 * GB, 50 * GB), DS.OK)
        self.assertEqual(f(100 * GB, 4 * GB), DS.LOW)  # under 5 GB
        self.assertEqual(f(15 * GB, 1.4 * GB), DS.LOW)  # under 10%
        self.assertEqual(f(1000 * GB, 90 * GB), DS.LOW)  # 9%
        self.assertEqual(f(1000 * GB, 110 * GB), DS.OK)
        self.assertEqual(f(100 * GB, 0.9 * GB), DS.ALMOST)
        self.assertEqual(f(30 * GB, 6 * GB, need_next=int(5.6 * GB)), DS.ALMOST)  # next copy plus 500 MB
        self.assertEqual(f(30 * GB, 6 * GB, need_next=int(5 * GB)), DS.OK)
        self.assertEqual(f(100 * GB, 50 * GB, refused=True), DS.FULL)
        self.assertEqual(f(None, None), DS.OK)

    def test_space_errors(self):
        self.assertTrue(DS.is_space_error(OSError(errno.ENOSPC, "x")))
        self.assertFalse(DS.is_space_error(OSError(errno.EIO, "x")))
        self.assertFalse(DS.is_space_error(ValueError("x")))


class Space(Base):
    def test_almost_full_pauses_the_drive_copy_only(self):
        self.usage = Usage(100 * GB, 99.5 * GB, 0.5 * GB)
        self.write()
        r = self.run_week(SUN + HOUR)
        self.assertEqual((r.status, r.why), ("held", "Google Drive is almost full"))
        self.assertEqual(DB.copies(self.drive, ME), [])
        self.assertEqual(self.local.backup(SUN + HOUR, "manual").status, "backed_up")  # local backups go on
        self.assertTrue(self.space.blocks_package(SUN + HOUR))
        self.usage = Usage(100 * GB, 50 * GB, 50 * GB)  # space freed
        self.space.check(SUN + 7 * HOUR)
        self.assertEqual(self.run_week(SUN + 7 * HOUR).status, "backed_up")

    def test_measures_the_account_and_flickrsyncs_own_folders(self):
        (self.drive / "shared" / "ledger" / ME).mkdir(parents=True)
        (self.drive / "shared" / "ledger" / ME / "2027-01.jsonl").write_bytes(b"x" * 1000)
        (self.drive / "shared" / "computers").mkdir()
        (self.drive / "shared" / "computers" / "bbbbbb.json").write_bytes(b"y" * 300)
        (self.drive / "export").mkdir()
        (self.drive / "export" / f"{ME}.fsdb.gz").write_bytes(b"z" * 200)
        card = self.space.check(SUN)
        self.assertEqual(card["flickrsync"]["by_folder"]["shared"], 1300)
        self.assertEqual(card["flickrsync"]["by_folder"]["export"], 200)
        self.assertEqual(card["flickrsync"]["mine"], 1200)
        a = card["account"]
        self.assertEqual((a["total"], a["used"], a["free"]), (100 * GB, 20 * GB, 80 * GB))
        self.assertEqual(a["other"], 20 * GB - 1500)
        self.assertEqual(card["level"], DS.OK)
        self.assertIn("isn't FlickrSync's", card["note"])

    def test_unreadable_volume_still_shows_flickrsyncs_use(self):
        def broken(path):
            raise OSError("no such volume")

        sp = DS.DriveSpace(self.data, self.drive, ME, usage=broken)
        (self.drive / "backups").mkdir()
        (self.drive / "backups" / "f").write_bytes(b"x" * 10)
        card = sp.check(SUN)
        self.assertFalse(card["known"])
        self.assertEqual(card["flickrsync"]["total"], 10)
        self.assertEqual(card["level"], DS.OK)

    def test_checked_every_six_hours(self):
        self.assertTrue(self.space.due(SUN))
        self.space.check(SUN)
        self.assertFalse(self.space.due(SUN + 5 * HOUR))
        self.assertTrue(self.space.due(SUN + 6 * HOUR))

    def test_weekly_growth_from_the_daily_totals(self):
        (self.drive / "shared").mkdir()
        f = self.drive / "shared" / "a"
        for day in range(8):
            f.write_bytes(b"x" * (1000 + day * 100))
            self.space.check(SUN + day * DAY)
        self.assertEqual(self.space.card(SUN + 8 * DAY)["weekly_growth"], 700)

    def test_the_state_file_stays_small(self):
        for day in range(90):
            self.space.check(SUN + day * DAY)
        self.assertLess((self.data / DS.STATE_FILE).stat().st_size, 2048)


class Takeover(Base):
    def heartbeat(self, computer, last_seen):
        from flickrcommon import exchange
        p = exchange.heartbeat_file(self.drive / "shared", computer)
        F.atomic_write_json(p, {"v": 1, "last_seen_t": last_seen})

    def test_only_after_24_hours_of_silence(self):
        shared = self.drive / "shared"
        self.heartbeat("bbbbbb", SUN)
        self.assertEqual(DB.silent_for(shared, "bbbbbb", SUN + HOUR), HOUR)
        self.assertFalse(DB.takeover_allowed(shared, "bbbbbb", SUN + 23 * HOUR))
        self.assertTrue(DB.takeover_allowed(shared, "bbbbbb", SUN + 24 * HOUR))
        self.assertTrue(DB.takeover_allowed(shared, "cccccc", SUN))  # never seen: nothing to clash with

    def test_lists_the_computers_with_copies(self):
        self.write()
        self.run_week(SUN + HOUR)
        other = self.drive / "backups" / "bbbbbb"
        other.mkdir()
        (other / "flickrsync-drive-bbbbbb-20260101-0300.zip").write_bytes(b"x")
        (other / "junk.txt").write_bytes(b"x")
        self.assertEqual([(c, n) for c, _, n in DB.computers(self.drive)], [(ME, 1), ("bbbbbb", 1)])


class StartUpFallback(Base):
    def lose_everything_local(self):
        self.db.close()
        self.local.close()
        import shutil
        shutil.rmtree(self.data / "backups")
        (self.data / "state.db").write_bytes(b"not a database" * 100)
        (self.data / "login.json").unlink()

    def test_with_no_local_backup_the_drive_copy_is_used_and_login_is_asked_for(self):
        self.write("mark")
        self.run_week(SUN + HOUR)
        self.lose_everything_local()
        rec = R.startup(self.data, SUN + 2 * DAY, drive_folder=self.drive)
        rep = rec.report
        self.assertEqual((rep.action, rep.from_drive, rep.reconnect), ("restored", True, True))
        self.assertIn("state.db", rep.restored)
        self.assertTrue(rep.restored_from.startswith("flickrsync-drive-"))
        self.assertIn("Google Drive copy", rec.banner())
        self.assertIn("connect Flickr again", rec.banner())
        self.assertFalse((self.data / "login.json").exists())  # never brought back
        db = D.Database(self.data)
        self.addCleanup(db.close)
        self.assertIsNotNone(db.get_state("mark"))

    def test_a_local_backup_is_preferred(self):
        self.write("mark")
        self.run_week(SUN + HOUR)
        self.db.close()
        self.local.close()
        (self.data / "state.db").write_bytes(b"not a database" * 100)
        rec = R.startup(self.data, SUN + 2 * DAY, drive_folder=self.drive)
        self.assertFalse(rec.report.from_drive)
        self.assertTrue(rec.report.restored_from.startswith("flickrsync-backup-"))

    def test_a_damaged_drive_copy_is_skipped_for_an_older_good_one(self):
        for week in range(2):
            self.write(f"m{week}")
            self.run_week(SUN + week * 7 * DAY + HOUR)
        newest, older = DB.copies(self.drive, ME)
        newest.path.write_bytes(b"truncated")
        self.lose_everything_local()
        rec = R.startup(self.data, SUN + 9 * DAY, drive_folder=self.drive)
        self.assertEqual(rec.report.restored_from, older.name)

    def test_without_any_copy_it_starts_fresh(self):
        self.db.close()
        self.local.close()
        import shutil
        shutil.rmtree(self.data / "backups", ignore_errors=True)
        (self.data / "state.db").write_bytes(b"not a database" * 100)
        rec = R.startup(self.data, SUN + DAY, drive_folder=self.drive)
        self.assertEqual(rec.report.action, "fresh")
        self.assertFalse(rec.report.from_drive)


class Report(Base):
    def test_every_name_in_the_data_folder_is_in_the_table(self):
        self.write()
        self.local.backup(SUN, "manual")
        loc = FP.local(self.data)
        self.assertEqual(loc["unknown"], [])
        self.assertGreater(dict(loc["rows"])["Local backups"], 0)
        self.assertEqual(loc["total"], sum(n for _, n in loc["rows"]))

    def test_an_unlisted_file_is_reported(self):
        (self.data / "mystery.bin").write_bytes(b"x" * 10)
        self.assertEqual(FP.local(self.data)["unknown"], [("mystery.bin", 10)])

    def test_the_drive_table(self):
        self.write()
        self.run_week(SUN + HOUR)
        (self.drive / "stray.txt").write_text("x")
        drv = FP.drive(self.drive, ME)
        self.assertEqual(drv["unknown"], ["stray.txt"])
        self.assertEqual(drv["mine"], dict(drv["rows"])["backups"])
        text = FP.format_report(FP.local(self.data), drv)
        self.assertIn("Local backups", text)
        self.assertIn("NOT IN THE TABLE: stray.txt", text)


if __name__ == "__main__":
    unittest.main()
