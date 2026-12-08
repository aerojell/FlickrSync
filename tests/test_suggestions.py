"""Step 9d-4c: the known drives your other computers have (decision #171)."""
import json
import os
import shutil
import unittest
from unittest import mock

import support  # noqa: F401  (makes the repository importable)
from cedarwoodcommon import volumes
from flickrsync import drives, scanner, suggestions
from flickrsync.db import MODE
from test_jobs import JobsBase
from test_services import NOW

PEER, VOL = "bbbbbb", "AAAA-BBBB"


class Base9d4c(JobsBase):
    def setUp(self):
        super().setUp()
        self.s = self.build()
        self.drive = self.tmp / "drive"
        (self.drive / "Archive").mkdir(parents=True)
        self.plugged = True
        self.info = volumes.VolumeInfo(VOL, "ARCHIVE", "NTFS", True, str(self.drive))
        root = str(self.drive)

        def lookup(path):
            inside = scanner._inside(scanner._norm(path), scanner._norm(root))
            return self.info if self.plugged and inside else None
        for target, kw in (("mount_roots", {"side_effect": lambda: [root] if self.plugged else []}),
                           ("volume_for_path", {"side_effect": lookup})):
            patcher = mock.patch.object(volumes, target, **kw)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.peer = drives.KnownDrives(self.s.shared, PEER)
        self.peer.note_drive(VOL, "ARCHIVE", NOW)
        self.sug = self.s.suggestions

    def rows(self):
        self.sug.refresh(NOW)
        return {r["path"]: r for r in self.sug.rows}


class TestList(Base9d4c):
    def test_connected_missing_and_disconnected(self):
        self.peer.add_folder(VOL, "Archive", MODE.WATCHED, NOW)
        self.peer.add_folder(VOL, "Gone", MODE.WATCHED, NOW)
        self.peer.add_folder("CCCC-DDDD", "Wedding", MODE.ONCE, NOW)
        got = self.rows()
        self.assertEqual({p: r["state"] for p, r in got.items()},
                         {"Archive": "connected", "Gone": "missing", "Wedding": "disconnected"})
        self.assertEqual(self.sug.rows[-1]["path"], "Wedding")  # connected ones first
        self.assertEqual(self.sug.drive_count(), 2)

    def test_a_folder_already_added_here_is_not_offered_even_with_the_drive_away(self):
        self.peer.add_folder(VOL, "Archive", MODE.WATCHED, NOW)
        self.s.add_folder(str(self.drive / "Archive"), MODE.WATCHED)
        self.assertEqual(self.rows(), {})
        self.plugged = False
        self.assertEqual(self.rows(), {})

    def test_nothing_to_offer_asks_the_system_nothing(self):
        self.sug.refresh(NOW)
        volumes.mount_roots.assert_not_called()

    def test_a_drive_is_not_asked_again_within_ten_minutes(self):
        self.peer.add_folder(VOL, "Archive", MODE.WATCHED, NOW)
        self.rows()
        self.rows()
        self.assertEqual(volumes.volume_for_path.call_count, 1)


class TestActions(Base9d4c):
    def test_adding_an_upload_once_folder_keeps_its_tags_and_completion(self):
        self.peer.add_folder(VOL, "Archive", MODE.ONCE, NOW, ["wedding"], NOW - 50)
        self.peer.record_result(VOL, "Archive", NOW, completed_t=NOW - 100)
        fid = self.sug.add(VOL, "Archive")
        row = self.database.con.execute("SELECT mode, completed_t, tags, tags_t FROM folders WHERE id = ?",
                                        (fid,)).fetchone()
        self.assertEqual((row[0], row[1], json.loads(row[2]), row[3]), (MODE.ONCE, NOW - 100, ["wedding"], NOW - 50))
        self.assertEqual(self.sug.rows, [])

    def test_add_is_refused_once_the_drive_has_gone(self):
        self.peer.add_folder(VOL, "Archive", MODE.WATCHED, NOW)
        self.rows()
        self.plugged = False
        with self.assertRaises(scanner.FolderError):
            self.sug.add(VOL, "Archive")
        self.assertEqual(self.database.con.execute("SELECT count(*) FROM folders").fetchone()[0], 0)

    def test_dismiss_is_remembered_and_capped(self):
        self.peer.add_folder(VOL, "Archive", MODE.WATCHED, NOW)
        self.database.set_state(suggestions.STATE_KEY, json.dumps([["v", str(i)] for i in range(200)]))
        self.rows()
        self.sug.dismiss(VOL, "Archive")
        self.assertEqual(self.rows(), {})
        kept = json.loads(self.database.get_state(suggestions.STATE_KEY))
        self.assertEqual((len(kept), kept[0], kept[-1]), (200, ["v", "1"], [VOL, "Archive"]))

    def test_removing_a_folder_takes_it_out_of_our_shared_list(self):
        mine = drives.KnownDrives(self.s.shared, self.s.me)
        fid = self.s.add_folder(str(self.drive / "Archive"), MODE.WATCHED)
        mine.note_drive(VOL, "ARCHIVE", NOW)
        mine.add_folder(VOL, "Archive", MODE.WATCHED, NOW)
        self.s.remove_folder(fid)
        self.assertEqual(mine.mine()[VOL].folders, {})


class TestSamePlaceOnTheDrive(Base9d4c):
    def move_drive(self, name):
        """The drive comes back under another letter or mount point."""
        new = self.tmp / name
        self.drive.rename(new)
        self.drive = new
        self.info = volumes.VolumeInfo(VOL, "ARCHIVE", "NTFS", True, str(new))
        root = str(new)
        volumes.mount_roots.side_effect = lambda: [root]
        volumes.volume_for_path.side_effect = lambda p: self.info

    def test_a_new_letter_does_not_offer_the_folder_again(self):
        self.peer.add_folder(VOL, "Archive", MODE.WATCHED, NOW)
        self.s.add_folder(str(self.drive / "Archive"), MODE.WATCHED)
        self.database.con.execute("UPDATE folders SET vol = ?", (VOL,))
        self.move_drive("other-letter")
        self.assertEqual(self.rows(), {})

    def mine_with(self, *rels):
        mine = drives.KnownDrives(self.s.shared, self.s.me)
        mine.note_drive(VOL, "ARCHIVE", NOW)
        for rel in rels:
            mine.add_folder(VOL, rel, MODE.WATCHED, NOW)
        return mine

    def add(self, rel):
        folder = self.drive.joinpath(*rel.split("/"))
        folder.mkdir(parents=True, exist_ok=True)
        fid = self.s.add_folder(str(folder), MODE.WATCHED)
        self.database.con.execute("UPDATE folders SET vol = ?", (VOL,))
        return fid

    def test_removing_a_folder_leaves_one_with_a_similar_path(self):
        mine = self.mine_with("Photos", "Backup/Photos")
        self.add("Photos")
        self.s.remove_folder(self.add("Backup/Photos"))
        self.assertEqual(list(mine.mine()[VOL].folders), ["Photos"])

    def test_without_a_noted_place_only_the_longest_match_goes(self):
        mine = self.mine_with("Photos", "Backup/Photos")
        suggestions.forget_shared(self.database, self.s.shared, self.s.me, VOL, None,
                                  str(self.drive / "Backup" / "Photos"), NOW)
        self.assertEqual(list(mine.mine()[VOL].folders), ["Photos"])

    def test_the_drives_job_does_not_write_back_a_folder_removed_meanwhile(self):
        fid = self.add("Archive")
        real = drives.KnownDrives.note_drive

        def remove_first(known, *args):
            self.s.remove_folder(fid)
            return real(known, *args)
        with mock.patch.object(drives.KnownDrives, "note_drive", remove_first):
            self.s.jobs.drives(NOW)
        self.assertEqual(drives.KnownDrives(self.s.shared, self.s.me).mine()[VOL].folders, {})


class TestLockedFile(Base9d4c):
    def test_a_file_held_by_another_program_is_read_again(self):
        self.peer.add_folder(VOL, "Archive", MODE.WATCHED, NOW)
        held = mock.patch("cedarwoodcommon.files.open", side_effect=PermissionError, create=True)
        with held:
            self.assertEqual(self.rows(), {})
        self.assertEqual(list(self.rows()), ["Archive"])


class TestRoutes(Base9d4c):
    def route(self, add):
        from flickrsync import api
        posts = {}
        dash = mock.Mock()
        dash.post.side_effect = lambda path, run: posts.__setitem__(path, run)
        api.register(dash, self.s)
        return posts["/api/drives/add" if add else "/api/drives/dismiss"]

    def test_add_and_dismiss(self):
        self.peer.add_folder(VOL, "Archive", MODE.WATCHED, NOW)
        self.peer.add_folder(VOL, "Gone", MODE.WATCHED, NOW)
        self.rows()
        self.assertEqual(self.route(True)({"vol": VOL})[0], 400)
        self.assertEqual(self.route(True)({"vol": VOL, "path": "Gone"})[0], 400)
        self.assertEqual(self.route(False)({"vol": VOL, "path": "Gone"})[0], 200)
        self.assertEqual(self.route(True)({"vol": VOL, "path": "Archive"})[0], 200)
        self.assertEqual(self.sug.rows, [])


class TestQuickFirstScan(Base9d4c):
    def share_a_list(self):
        photo = self.drive / "Archive" / "a.jpg"
        photo.write_bytes(b"x" * 100)
        os.utime(photo, (NOW - 3600, NOW - 3600))
        fid = self.s.add_folder(str(photo.parent), MODE.WATCHED)
        self.s.jobs._scan(fid, NOW, full=True)
        self.database.con.execute("UPDATE files SET sha1 = ?", (b"\x07" * 20,))
        drives.DriveIndexes(self.s.drive_folder, PEER, self.s.work).write(self.database, VOL, "ARCHIVE",
                                                                           {fid: "Archive"}, NOW)
        self.s.remove_folder(fid)
        return photo

    def first_scan(self, photo):
        fid = self.s.add_folder(str(photo.parent), MODE.WATCHED)
        self.s._volumes.clear()
        self.s.jobs._scan(fid, NOW, full=False)
        return self.database.con.execute("SELECT name, sha1 FROM files").fetchall()

    def test_the_other_computers_fingerprints_are_used(self):
        photo = self.share_a_list()
        self.assertEqual(self.first_scan(photo), [("a.jpg", b"\x07" * 20)])

    def test_listed_files_are_not_matched_before_the_scan_has_checked_them(self):
        photo = self.share_a_list()
        fid = self.s.add_folder(str(photo.parent), MODE.WATCHED)
        self.s._volumes.clear()
        with mock.patch.object(scanner, "scan_folder", return_value=scanner.ScanResult(status="stopped")):
            self.s.jobs._scan(fid, NOW, full=False)
        self.assertEqual(self.database.con.execute("SELECT count(*) FROM files").fetchone()[0], 1)
        self.assertEqual(self.waiting_for_a_check(), [])
        self.s.jobs._scan(fid, NOW, full=False)
        self.assertEqual(self.waiting_for_a_check(), ["a.jpg"])

    def waiting_for_a_check(self):
        seen = []
        with mock.patch.object(self.s.matcher, "ready", return_value=True), mock.patch.object(type(self.s.matcher), "_check_one",
                               lambda m, row, *a: seen.append(self.database.con.execute(
                                   "SELECT name FROM files WHERE id = ?", (row[0],)).fetchone()[0])):
            self.s.matcher.check_pending(NOW)
        return seen

    def test_a_folder_with_only_other_files_is_not_filled_from_the_list(self):
        photo = self.share_a_list()
        photo.unlink()
        (photo.parent / "Thumbs.db").write_bytes(b"x")
        self.assertEqual(self.first_scan(photo), [])
        self.assertEqual(self.s.jobs.offline, set())

    def test_a_damaged_list_means_a_normal_scan(self):
        photo = self.share_a_list()
        drives.DriveIndexes(self.s.drive_folder, PEER, self.s.work).mine(VOL).write_bytes(b"not a list")
        self.assertEqual(self.first_scan(photo), [("a.jpg", None)])

    def test_an_empty_folder_is_not_filled_from_the_list(self):
        photo = self.share_a_list()
        photo.unlink()
        self.assertEqual(self.first_scan(photo), [])
        self.assertEqual(self.s.jobs.offline, set())


class TestMountRoots(unittest.TestCase):
    def test_this_computers_drive_is_listed(self):
        here = volumes.mount_roots()
        self.assertTrue(here)
        self.assertTrue(all(os.path.isdir(r) for r in here[:1]))


if __name__ == "__main__":
    unittest.main()
