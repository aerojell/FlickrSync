"""Decisions #237 and #239: an upload-once drive is noticed when it goes and when it returns, with no rescan, and a
folder follows its drive to a new letter."""
import os
import unittest
from unittest import mock

import support  # noqa: F401  (makes the repository importable)
from cedarwoodcommon import volumes
from flickrsync import db as D
from flickrsync import jobs as J
from flickrsync import scanner, views
from flickrsync.db import STATUS
from test_jobs import JobsBase
from test_services import NOW

VOL = "ABCD-1234"


def info(vol, mount):
    return volumes.VolumeInfo(vol, "Trip", "NTFS", True, mount)


class DriveWatch(JobsBase):
    def once(self):
        """An upload-once folder that has been scanned and has files waiting (uploads are not running)."""
        patch = mock.patch.object(volumes, "volume_for_path", side_effect=lambda root: info(VOL, root))
        patch.start()  # every path is on the drive with this ID, unless a test says otherwise
        self.addCleanup(patch.stop)
        s = self.build()
        fid = self.add_folder(D.MODE.ONCE)
        self.database.con.execute("UPDATE folders SET vol = ? WHERE id = ?", (VOL, fid))
        self.make("a.jpg")
        self.tick("watcher")
        self.assertEqual(self.status("a.jpg"), STATUS.PENDING)
        return s, fid

    def test_goes_offline_and_back_with_no_rescan(self):
        s, fid = self.once()
        away = self.tmp / "away"
        self.photos.rename(away)
        t = self.later("watcher", NOW + 120)
        self.assertIn(fid, s.jobs.offline)  # noticed without pressing Rescan
        away.rename(self.photos)
        self.later("watcher", t + 120)
        self.assertNotIn(fid, s.jobs.offline)  # and noticed again, with no 6-hour wait

    def test_an_idle_drive_is_not_looked_at(self):
        s, fid = self.once()
        self.database.con.execute("UPDATE files SET status = ?", (STATUS.UPLOADED,))
        with mock.patch.object(J.Jobs, "_drive_here") as here:
            self.later("watcher", NOW + 120)
        here.assert_not_called()  # nothing waits: the drive may sleep

    def test_rescan_works_while_offline_and_reads_the_drive_in_full_when_back(self):
        s, fid = self.once()
        away = self.tmp / "away"
        self.photos.rename(away)
        t = self.later("watcher", NOW + 120)
        s.rescan_folder(fid)
        t = self.later("watcher", t + 60)
        self.assertIn(fid, s.jobs.offline)
        self.assertIn(fid, s.jobs.rescan_requests)  # kept: only the drive was checked
        away.rename(self.photos)
        self.make("b.jpg")
        self.later("watcher", t + 120)
        self.assertNotIn(fid, s.jobs.offline)
        self.assertEqual(self.status("b.jpg"), STATUS.PENDING)  # the full read found the new file

    def test_a_different_drive_at_the_old_letter_is_not_this_drive(self):
        s, fid = self.once()
        away = self.tmp / "away"
        self.photos.rename(away)
        t = self.later("watcher", NOW + 120)
        self.photos.mkdir()  # another disk took the letter
        with mock.patch.object(volumes, "volume_for_path", return_value=info("FFFF-0000", str(self.tmp))), \
                mock.patch.object(volumes, "mount_roots", return_value=[]):
            self.later("watcher", t + 120)
        self.assertIn(fid, s.jobs.offline)

    def test_the_folder_follows_its_drive_to_a_new_letter(self):
        s, fid = self.once()
        old = self.tmp / "J"
        new = self.tmp / "K"
        old.mkdir()
        new.mkdir()
        # the folder is at J:\photos, which is gone; the same drive (same ID) is at K:
        (new / "photos").mkdir()
        (new / "photos" / "a.jpg").write_bytes((self.photos / "a.jpg").read_bytes())
        self.database.con.execute("UPDATE folders SET path = ? WHERE id = ?", (str(old / "photos"), fid))
        fake = lambda root: info(VOL, str(new) + os.sep) if root.startswith(str(new)) else info("1111-2222", root)  # noqa: E731
        with mock.patch.object(J.Jobs, "_root_of", staticmethod(lambda p: str(old) + os.sep)), \
                mock.patch.object(volumes, "mount_roots", return_value=[str(new)]), \
                mock.patch.object(volumes, "volume_for_path", side_effect=fake):
            s.jobs.offline.add(fid)
            self.later("watcher", NOW + 120)
        path = self.database.con.execute("SELECT path FROM folders WHERE id = ?", (fid,)).fetchone()[0]
        self.assertEqual(os.path.normcase(path), os.path.normcase(str(new / "photos")))
        self.assertNotIn(fid, s.jobs.offline)
        row = [f for f in views.folders_section(s) if f["id"] == fid][0]
        self.assertEqual(row["moved"]["from"], str(old / "photos"))
        s.dismiss_folder_moved(fid)  # Got it
        row = [f for f in views.folders_section(s) if f["id"] == fid][0]
        self.assertIsNone(row["moved"])

    def test_a_move_onto_a_folder_already_added_is_refused(self):
        s, fid = self.once()
        old = self.tmp / "J"
        new = self.tmp / "K"
        old.mkdir()
        (new / "photos").mkdir(parents=True)
        self.database.con.execute("UPDATE folders SET path = ? WHERE id = ?", (str(old / "photos"), fid))
        scanner.add_folder(self.database, str(new / "photos"), D.MODE.WATCHED, NOW)  # already added here
        with mock.patch.object(J.Jobs, "_root_of", staticmethod(lambda p: str(old) + os.sep)), \
                mock.patch.object(volumes, "mount_roots", return_value=[str(new)]), \
                mock.patch.object(volumes, "volume_for_path",
                                  side_effect=lambda r: info(VOL, str(new) + os.sep) if r == str(new) else None):
            s.jobs.offline.add(fid)
            self.later("watcher", NOW + 120)
        path = self.database.con.execute("SELECT path FROM folders WHERE id = ?", (fid,)).fetchone()[0]
        self.assertEqual(path, str(old / "photos"))  # unchanged
        self.assertEqual(s.jobs.blocked.get(fid), os.path.join(str(new) + os.sep, "photos"))
        self.assertIn(fid, s.jobs.offline)

    def test_resume_looks_at_the_drives_at_once(self):
        s, fid = self.once()
        s.jobs._looked[fid] = NOW + 10
        s.set_user_pause(True)
        s.set_user_pause(False)
        self.assertEqual(s.jobs._looked, {})

    def follow_setup(self, fid):
        """The folder is at J:\\photos (gone); the same drive is at K:\\photos. Returns the patches for the real lookups."""
        old, new = self.tmp / "J", self.tmp / "K"
        old.mkdir(exist_ok=True)
        (new / "photos").mkdir(parents=True, exist_ok=True)
        self.database.con.execute("UPDATE folders SET path = ? WHERE id = ?", (str(old / "photos"), fid))
        return old, new

    def following(self, old, new, roots, ids):
        return (mock.patch.object(J.Jobs, "_root_of", staticmethod(lambda p: str(old) + os.sep)),
                mock.patch.object(volumes, "mount_roots", return_value=roots),
                mock.patch.object(volumes, "volume_for_path",
                                  side_effect=lambda r: info(ids[r], r + os.sep) if r in ids else info(VOL, r)))

    def test_an_online_folder_whose_letter_another_disk_took_goes_offline(self):
        s, fid = self.once()
        self.assertNotIn(fid, s.jobs.offline)
        with mock.patch.object(volumes, "volume_for_path", return_value=info("FFFF-0000", str(self.tmp))):
            self.later("watcher", NOW + 120)
        self.assertIn(fid, s.jobs.offline)  # the files at that letter are not this drive's

    def test_a_second_look_within_a_minute_does_nothing(self):
        s, fid = self.once()
        with mock.patch.object(J.Jobs, "_drive_here", return_value=True) as here:
            s.jobs.scan(NOW + 100)
            s.jobs.scan(NOW + 130)
            s.jobs.scan(NOW + 170)
        self.assertEqual(here.call_count, 2)  # at +100 and +170, not at +130

    def test_resume_makes_the_next_pass_look(self):
        s, fid = self.once()
        with mock.patch.object(J.Jobs, "_drive_here", return_value=True) as here:
            s.jobs.scan(NOW + 100)
            s.set_user_pause(True)
            s.set_user_pause(False)
            s.jobs.scan(NOW + 110)
        self.assertEqual(here.call_count, 2)

    def test_a_rescan_pressed_while_offline_is_recorded_when_the_drive_is_back(self):
        s, fid = self.once()
        away = self.tmp / "away"
        self.photos.rename(away)
        t = self.later("watcher", NOW + 120)
        s.rescan_folder(fid)
        t = self.later("watcher", t + 60)
        away.rename(self.photos)
        self.later("watcher", t + 120)
        row = self.database.con.execute("SELECT rescan_t FROM folders WHERE id = ?", (fid,)).fetchone()
        self.assertIsNotNone(row[0])  # the row shows "Last rescan ..."

    def test_the_same_letter_is_not_followed(self):
        s, fid = self.once()
        old, new = self.follow_setup(fid)
        a, b, c = self.following(old, new, [str(old)], {str(old): VOL})
        with a, b, c:
            s.jobs.offline.add(fid)
            self.later("watcher", NOW + 120)
        self.assertEqual(self.database.con.execute("SELECT path FROM folders WHERE id = ?", (fid,)).fetchone()[0],
                         str(old / "photos"))

    def test_two_drives_with_one_id_are_not_followed(self):
        s, fid = self.once()
        old, new = self.follow_setup(fid)
        other = self.tmp / "L"
        (other / "photos").mkdir(parents=True)
        a, b, c = self.following(old, new, [str(new), str(other)], {str(new): VOL, str(other): VOL})
        with a, b, c:
            s.jobs.offline.add(fid)
            self.later("watcher", NOW + 120)
        self.assertEqual(self.database.con.execute("SELECT path FROM folders WHERE id = ?", (fid,)).fetchone()[0],
                         str(old / "photos"))

    def test_a_move_inside_or_around_another_folder_is_refused(self):
        s, fid = self.once()
        old, new = self.follow_setup(fid)
        scanner.add_folder(self.database, str(new), D.MODE.WATCHED, NOW)  # K:\ itself is added: photos would be nested
        a, b, c = self.following(old, new, [str(new)], {str(new): VOL})
        with a, b, c:
            s.jobs.offline.add(fid)
            self.later("watcher", NOW + 120)
        self.assertEqual(self.database.con.execute("SELECT path FROM folders WHERE id = ?", (fid,)).fetchone()[0],
                         str(old / "photos"))
        self.assertIn(fid, s.jobs.blocked)

    def test_drive_ids_are_read_once_for_each_root_so_a_sleeping_drive_is_not_woken(self):
        s, fid = self.once()
        old, new = self.follow_setup(fid)
        a, b, c = self.following(old, new, [str(new), str(old)], {str(new): "9999-9999", str(old): "8888-8888"})
        with a, b, c as read:
            s.jobs.offline.add(fid)
            t = self.later("watcher", NOW + 120)
            self.later("watcher", t + 180)
            reads = [call.args[0] for call in read.call_args_list]
        self.assertEqual(reads.count(str(new)), 1)  # not asked again at each look

    def test_forgetting_a_folder_clears_its_moved_note_and_pending_read(self):
        s, fid = self.once()
        self.database.set_state(f"moved:{fid}", '{"from": "J:\\\\a", "to": "K:\\\\a", "t": 1}')
        s.jobs.pending_full.add(fid)
        s.jobs.forget_folder(fid)
        self.assertIsNone(self.database.get_state(f"moved:{fid}"))
        self.assertNotIn(fid, s.jobs.pending_full)

    def test_a_moved_note_expires_after_seven_days(self):
        s, fid = self.once()
        self.database.set_state(f"moved:{fid}", '{"from": "J:\\\\a", "to": "K:\\\\a", "t": %d}' % NOW)
        s.jobs._expire_moved(NOW + 6 * 86400)
        self.assertIsNotNone(self.database.get_state(f"moved:{fid}"))
        s.jobs._expire_moved(NOW + 8 * 86400)
        self.assertIsNone(self.database.get_state(f"moved:{fid}"))

    @unittest.skipUnless(os.name == "nt", "drive letters")
    def test_the_real_root_of_a_windows_path(self):
        self.assertEqual(J.Jobs._root_of("K:\\Trips\\2024"), "K:\\")


if __name__ == "__main__":
    unittest.main()
