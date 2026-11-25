"""Step 8d-3: pause reasons, the other apps' hooks, shared drive lists and fingerprint reuse."""
import hashlib
import unittest
from unittest import mock

import support  # noqa: F401  (makes the repository importable)
from flickrsync import drives
from flickrsync import jobs as J
from flickrsync import services as S
from flickrsync.services import NO_SPACE
from test_jobs import JobsBase, item
from test_matcher import OLD
from test_services import NOW


class FakeRecovery:
    def __init__(self):
        self.pending = ["replay", "rescan"]
        self.calls = []

    def pause_reason(self):
        return "Recovering from a backup" if self.pending else None

    def catch_up(self, database, **kw):
        self.calls.append(("catch_up", kw["shared"]))

    def finish(self, database, **kw):
        self.calls.append(("finish", sorted(kw["online_folders"])))
        self.pending = []
        return True


class TestPauses(JobsBase):
    items = [item(1)]

    def test_recovery_pauses_uploads_until_it_is_finished(self):
        self.ctx.recovery = rec = FakeRecovery()
        s = self.build()
        self.assertEqual(s.engine.pause_reason(), "Recovering from a backup")
        fid = self.add_folder()
        self.tick("uploader")
        self.assertEqual([c[0] for c in rec.calls], ["catch_up", "finish"])
        self.assertEqual(rec.calls[1][1], [fid])
        self.assertIsNone(s.engine.pause_reason())

    def test_a_full_drive_pauses_uploads_and_clears(self):
        s = self.build()
        with mock.patch.object(s.drive_space, "blocks_uploads", return_value=True):
            self.tick("shared")
            self.assertEqual(s.engine.pause_reason(), NO_SPACE)
        self.tick("shared", NOW + 60)
        self.assertIsNone(s.engine.pause_reason())

    def test_a_pause_that_has_not_changed_does_not_wake_the_engine(self):
        s = self.build()
        with mock.patch.object(s.engine, "set_pause") as setp:
            s._refresh_pauses()
            s._refresh_pauses()
        setp.assert_not_called()

    def test_a_failed_heartbeat_write_is_told_to_drive_space(self):
        s = self.build()
        with mock.patch.object(s.heartbeats, "write", side_effect=OSError("down")), \
                mock.patch.object(s.drive_space, "write_failed") as failed:
            self.tick("shared")
        failed.assert_called_once()


class TestHooks(JobsBase):
    items = [item(1)]

    def test_two_heic_conversions_only_with_a_gigabyte_free(self):
        s = self.build()
        with mock.patch("flickrsync.services.memory.free_bytes", return_value=2 << 30):
            self.assertEqual(s.heic_slots(), 2)
        with mock.patch("flickrsync.services.memory.free_bytes", return_value=(1 << 30) - 1):
            self.assertEqual(s.heic_slots(), 1)
        with mock.patch("flickrsync.services.memory.free_bytes", return_value=None):
            self.assertEqual(s.heic_slots(), 1)

    def test_the_apps_exchange_leaves_a_missing_drive_alone(self):
        s = self.build()
        fid = self.add_folder()
        self.assertTrue(s._app_allowed(str(self.photos)))  # not removable
        with mock.patch.object(s, "is_removable", return_value=True):
            self.assertTrue(s._app_allowed(str(self.photos / "sub")))
            self.assertFalse(s._app_allowed(str(self.tmp / "elsewhere")))
            s.jobs.offline.add(fid)
            self.assertFalse(s._app_allowed(str(self.photos)))

    def prepare_photo(self):
        s = self.build()
        self.add_folder()
        p = self.make("a.jpg")
        self.tick("catalog")
        self.tick("watcher")
        self.database.con.execute("UPDATE folders SET vol = 'AAAA-BBBB'")
        self.database.con.commit()
        return s, p

    def test_another_apps_fingerprint_saves_hashing_but_only_on_an_exact_match(self):
        s, p = self.prepare_photo()
        sha = b"\x01" * 20
        asked = []

        def lookup(vol, rel, size, mtime):
            asked.append((vol, rel, size, mtime))
            return sha if mtime == OLD else None
        info = mock.Mock(mount=str(self.tmp), label="X")
        with mock.patch.object(s.local_apps, "fingerprint", side_effect=lookup), \
                mock.patch.object(s, "volume_for", return_value=info), \
                mock.patch("flickrsync.uploader.sha1_of") as hashed:
            self.tick("uploader")
        hashed.assert_not_called()
        self.assertEqual(asked[0][:2], ("AAAA-BBBB", "photos/a.jpg"))
        row = self.database.con.execute("SELECT sha1 FROM files WHERE name = 'a.jpg'").fetchone()
        self.assertEqual(row[0], sha)

    def test_a_badly_formed_fingerprint_is_ignored_and_the_file_is_hashed(self):
        s, p = self.prepare_photo()
        info = mock.Mock(mount=str(self.tmp), label="X")
        with mock.patch.object(s.local_apps, "fingerprint", return_value=b"short"), \
                mock.patch.object(s, "volume_for", return_value=info):
            self.tick("uploader")
        row = self.database.con.execute("SELECT sha1 FROM files WHERE name = 'a.jpg'").fetchone()
        self.assertEqual(row[0], hashlib.sha1(p.read_bytes()).digest())

    def test_a_failing_fingerprint_lookup_falls_back_to_hashing(self):
        s, p = self.prepare_photo()
        with mock.patch.object(s, "fingerprint_for", side_effect=RuntimeError("locked")):
            s.uploader._fingerprint = s.fingerprint_for
            self.tick("uploader")
        row = self.database.con.execute("SELECT sha1 FROM files WHERE name = 'a.jpg'").fetchone()
        self.assertEqual(row[0], hashlib.sha1(p.read_bytes()).digest())


class TestDrives(JobsBase):
    def prepare(self):
        s = self.build()
        fid = self.add_folder()
        self.make("a.jpg")
        self.tick("watcher")
        self.database.con.execute("UPDATE folders SET vol = 'AAAA-BBBB'")
        self.database.con.commit()
        info = mock.Mock(mount=str(self.tmp), label="Archive", removable=True)
        return s, fid, info

    def test_a_removable_drive_is_shared_with_the_other_computers(self):
        s, fid, info = self.prepare()
        with mock.patch.object(s, "is_removable", return_value=True), \
                mock.patch.object(s, "volume_for", return_value=info):
            self.tick("catalog")
        known = drives.KnownDrives(s.shared, s.me).mine()
        self.assertEqual(known["AAAA-BBBB"].label, "Archive")
        self.assertIn("photos", known["AAAA-BBBB"].folders)
        self.assertEqual(len(drives.DriveIndexes(s.drive_folder, s.me, s.work).copies("AAAA-BBBB")), 1)
        path = s.shared / "drives" / f"{s.me}.jsonl"
        before = path.stat().st_size
        with mock.patch.object(s, "is_removable", return_value=True), \
                mock.patch.object(s, "volume_for", return_value=info):
            s.jobs.drives(NOW + 700)  # nothing changed: nothing is written
        self.assertEqual(path.stat().st_size, before)

    def test_a_fixed_drive_is_not_shared(self):
        s, fid, info = self.prepare()
        info.removable = False
        with mock.patch.object(s, "volume_for", return_value=info):
            s.jobs.drives(NOW)
        self.assertFalse((s.shared / "drives" / f"{s.me}.jsonl").exists())

    def test_an_unplugged_drive_is_written_once_more_from_what_was_known(self):
        s, fid, info = self.prepare()
        with mock.patch.object(s, "is_removable", return_value=True), \
                mock.patch.object(s, "volume_for", return_value=info):
            s.jobs.drives(NOW)
            self.make("b.jpg")
            self.later("watcher", NOW + 7 * 3600)
            s.jobs.offline.add(fid)
            s.jobs.unplugged.add("AAAA-BBBB")
            with mock.patch.object(drives.DriveIndexes, "write", autospec=True) as write:
                s.jobs.drives(NOW + 7 * 3600 + 300)
        write.assert_called_once()
        self.assertEqual(s.jobs.unplugged, set())


class TestReviewFixes(JobsBase):
    """Decision #97: the findings of the code review after 8d."""
    items = [item(1)]

    def test_the_check_job_runs_again_only_after_real_progress(self):
        from flickrsync import matcher
        from flickrsync.engine import AGAIN
        s = self.build()
        res = matcher.CheckResult()
        res.checked, res.deferred = 0, 200  # 200 files that can't be checked now
        with mock.patch.object(s.matcher, "check_pending", return_value=res):
            self.assertIsNot(s.jobs.check(NOW), AGAIN)
        res = matcher.CheckResult()
        res.checked = 200
        with mock.patch.object(s.matcher, "check_pending", return_value=res):
            self.assertIs(s.jobs.check(NOW), AGAIN)

    def test_pause_reasons_are_worked_out_and_given_one_caller_at_a_time(self):
        import threading
        import time
        s = self.build()
        inside, worst = [0], [0]
        lock = threading.Lock()

        def slow(now):
            with lock:
                inside[0] += 1
                worst[0] = max(worst[0], inside[0])
            time.sleep(0.01)
            with lock:
                inside[0] -= 1
            return False
        threads = [threading.Thread(target=s._refresh_pauses) for _ in range(8)]
        with mock.patch.object(s.drive_space, "blocks_uploads", side_effect=slow):
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual(worst[0], 1)

    def test_asking_whether_a_folder_is_removable_does_not_ask_the_system_every_time(self):
        s = self.build()
        info = mock.Mock(removable=True)
        with mock.patch("flickrsync.services.volumes.volume_for_path", return_value=info) as ask:
            self.assertTrue(all(s.is_removable(str(self.photos)) for _ in range(5)))
        self.assertEqual(ask.call_count, 1)

    def test_the_apps_exchange_rule_works_before_the_jobs_exist(self):
        s = self.build()
        self.add_folder()
        s.jobs = None
        with mock.patch.object(s, "is_removable", return_value=True):
            self.assertTrue(s._app_allowed(str(self.photos)))

    def test_jobs_survive_the_shared_folder_being_rewired_away(self):
        s = self.build()
        for name in ("snapshots", "claims", "decisions", "peer_ledger", "uploader", "heartbeats", "settings_sync",
                     "remote_apps", "local_apps"):
            setattr(s, name, None)
        for run in (s.jobs.snapshot_import, s.jobs.snapshot_write, s.jobs.other_apps, s.jobs.ledgers,
                    s.jobs.shared_settings, s.jobs.flush_ledger, s.jobs.heartbeat):
            run(NOW)  # none of them raises

    def test_a_stale_unreachable_pause_is_cleared_when_the_drive_location_goes(self):
        s = self.build()
        with mock.patch.object(s.heartbeats, "write", side_effect=OSError("down")):
            self.tick("shared")
        self.assertEqual(s.engine.pause_reason(), J.UNREACHABLE)
        self.settings.set("drive_location", None, NOW + 5)
        s.rewire()
        self.assertEqual(s.engine.pause_reason(), S.NO_DRIVE)


if __name__ == "__main__":
    unittest.main()
