"""flickrsync.scanner: quick and full rescans, skips, removals, unplugged drives, folders."""
import os
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401
from flickrsync import db as D
from flickrsync import scanner as S

ST, RE = D.STATUS, D.REASON
NOW = 1_800_000_000
OLD = NOW - 86_400


class ScanCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "photos"
        self.root.mkdir()
        self.db = D.Database(Path(tmp.name) / "data")
        self.addCleanup(self.db.close)
        self.con = self.db.con
        self.fid = S.add_folder(self.db, str(self.root), D.MODE.WATCHED, NOW)
        self.t = NOW

    def make(self, rel, size=10, mtime=OLD):
        p = self.root.joinpath(*rel.split("/"))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * size)
        os.utime(p, (mtime, mtime))
        return p

    def settle(self):
        """Give every directory an old time, so a later change is visible."""
        for d in [self.root, *[p for p in self.root.rglob("*") if p.is_dir()]]:
            os.utime(d, (OLD, OLD))

    def scan(self, **kw):
        self.t += 1000
        kw.setdefault("now", self.t)
        return S.scan_folder(self.db, self.fid, fat=kw.pop("fat", False), **kw)

    def rows(self):
        return {(r[0]): r[1:] for r in self.con.execute(
            "SELECT CASE WHEN d.path='' THEN f.name ELSE d.path||'/'||f.name END, f.status, f.reason, f.kind "
            "FROM files f JOIN dirs d ON d.id=f.dir_id")}


class ClassifyTest(unittest.TestCase):
    def test_kinds_and_skips(self):
        L = S.Limits(photo=100, video=1000)
        self.assertEqual(S.classify("a.JPG", 5, L), (D.KIND.photo, ST.PENDING, None))
        self.assertEqual(S.classify("a.mov", 500, L), (D.KIND.video, ST.PENDING, None))
        self.assertEqual(S.classify("a.jpg", 0, L), (D.KIND.photo, ST.SKIPPED, RE.EMPTY))
        self.assertEqual(S.classify("a.jpg", 101, L), (D.KIND.photo, ST.SKIPPED, RE.TOO_LARGE))
        self.assertEqual(S.classify("a.mp4", 1001, L), (D.KIND.video, ST.SKIPPED, RE.TOO_LARGE))
        self.assertEqual(S.classify("a.NEF", 5, L), (None, ST.SKIPPED, RE.UNSUPPORTED))
        self.assertEqual(S.classify("a.jpg", 5, S.Limits(photos=False)), (D.KIND.photo, ST.SKIPPED, RE.TYPE_OFF))
        self.assertEqual(S.classify("a.mp4", 5, S.Limits(videos=False)), (D.KIND.video, ST.SKIPPED, RE.TYPE_OFF))
        self.assertEqual(S.classify("a.jpg", 5, S.Limits(videos=False))[1], ST.PENDING)
        self.assertEqual(S.classify("a.jpg", 0, S.Limits(photos=False))[2], RE.EMPTY)
        self.assertIsNone(S.classify("a.xmp", 5, L))
        self.assertIsNone(S.classify("notes.txt", 5, L))


class FullScanTest(ScanCase):
    def test_first_scan_records_media_only(self):
        self.make("a.jpg")
        self.make("sub/deep/b.heic")
        self.make("c.cr2")
        self.make("e.jpg", size=0)
        self.make("notes.txt")
        self.make("a.xmp")
        self.make(".hidden.jpg")
        self.make("(1) copy (1).jpg")  # a real name; only the shared-folder rules ignore "(1)"
        self.make("$RECYCLE.BIN/x.jpg")
        self.make(".Trash/y.jpg")
        r = self.scan()
        self.assertEqual((r.status, r.full, r.new), ("ok", True, 5))
        self.assertEqual(self.rows(), {
            "a.jpg": (ST.PENDING, None, D.KIND.photo), "sub/deep/b.heic": (ST.PENDING, None, D.KIND.photo),
            "c.cr2": (ST.SKIPPED, RE.UNSUPPORTED, None), "e.jpg": (ST.SKIPPED, RE.EMPTY, D.KIND.photo),
            "(1) copy (1).jpg": (ST.PENDING, None, D.KIND.photo)})
        self.assertIsNotNone(self.con.execute("SELECT scan_t FROM folders").fetchone()[0])
        self.assertEqual(D.folder_totals(self.db, self.fid)[(ST.PENDING, 0)][0], 3)

    def test_unchanged_files_are_not_touched(self):
        self.make("a.jpg")
        self.scan()
        self.con.execute("UPDATE files SET status = ?, flickr_id = 5", (ST.UPLOADED,))
        r = self.scan(full=True)
        self.assertEqual((r.new, r.changed, r.removed), (0, 0, 0))
        self.assertEqual(self.con.execute("SELECT status, flickr_id FROM files").fetchone(), (ST.UPLOADED, 5))

    def test_changed_file_is_rechecked(self):
        p = self.make("a.jpg")
        self.scan()
        self.con.execute("UPDATE files SET status=?, flickr_id=5, taken=7, sha1=x'00', how=1", (ST.SKIPPED,))
        self.con.execute("UPDATE files SET reason = ?", (RE.ON_FLICKR,))
        p.write_bytes(b"y" * 20)
        os.utime(p, (OLD + 5, OLD + 5))
        r = self.scan(full=True)
        self.assertEqual(r.changed, 1)
        self.assertEqual(self.con.execute("SELECT size, status, reason, flickr_id, taken, sha1, how FROM files"
                                          ).fetchone(), (20, ST.PENDING, None, None, None, None, None))

    def test_file_being_uploaded_is_left_alone(self):
        p = self.make("a.jpg")
        self.scan()
        self.con.execute("UPDATE files SET status = ?", (ST.UPLOADING,))
        p.write_bytes(b"y" * 20)
        os.utime(p, (OLD + 5, OLD + 5))
        self.assertEqual(self.scan(full=True).changed, 0)

    def test_recent_files_wait(self):
        self.make("a.jpg", mtime=NOW + 990)  # 10 s before the scan's clock
        r = self.scan()
        self.assertEqual((r.new, r.waiting), (0, 1))
        r = self.scan(now=NOW + 5000)
        self.assertEqual((r.new, r.waiting), (1, 0))

    def test_recent_file_is_found_by_a_quick_rescan_without_a_folder_change(self):
        self.make("sub/a.jpg", mtime=NOW + 990)
        self.settle()
        self.scan()
        self.settle()
        r = self.scan(now=NOW + 5000)  # quick: nothing changed in the folders
        self.assertEqual((r.full, r.new), (False, 1))

    def test_removed_files_and_folders(self):
        self.make("a.jpg")
        self.make("keep.jpg")
        self.make("sub/b.jpg")
        self.make("sub/c.jpg")
        self.scan()
        self.con.execute("UPDATE files SET status=?, reason=? WHERE name='b.jpg'", (ST.SKIPPED, RE.ON_FLICKR))
        self.con.execute("UPDATE files SET how=2, flickr_id=99 WHERE name='b.jpg'")
        self.con.execute("INSERT INTO review (file_id, t, why, cands) SELECT id, 1, 1, x'00' FROM files "
                         "WHERE name='c.jpg'")
        (self.root / "a.jpg").unlink()
        for f in (self.root / "sub").iterdir():
            f.unlink()
        (self.root / "sub").rmdir()
        r = self.scan(full=True)
        self.assertEqual(r.removed, 3)
        self.assertEqual(set(self.rows()), {"keep.jpg"})
        self.assertEqual(self.con.execute("SELECT count(*) FROM dirs").fetchone()[0], 1)
        self.assertEqual(self.con.execute("SELECT count(*) FROM review").fetchone()[0], 0)
        # the skipped one stays in the permanent log, the others leave quietly
        self.assertEqual(self.con.execute("SELECT folder_id, path, reason, how, flickr_id FROM skip_archive"
                                          ).fetchall(), [(self.fid, "sub/b.jpg", RE.ON_FLICKR, 2, 99)])
        self.assertEqual(D.folder_totals(self.db, self.fid), {(ST.PENDING, 0): (1, 10)})

    def test_populated_folder_that_looks_empty_keeps_its_records(self):
        self.make("a.jpg")
        self.make("sub/b.jpg")
        self.scan()
        for f in list(self.root.rglob("*.jpg")):
            f.unlink()
        (self.root / "sub").rmdir()
        r = self.scan(full=True)
        self.assertEqual(r.status, "offline")
        self.assertEqual(len(self.rows()), 2)

    def test_missing_root_is_offline_and_changes_nothing(self):
        self.make("a.jpg")
        self.scan()
        (self.root / "a.jpg").unlink()
        self.root.rmdir()
        for full in (True, False):
            r = self.scan(full=full)
            self.assertEqual(r.status, "offline")
        self.assertEqual(len(self.rows()), 1)

    def test_should_stop(self):
        for i in range(5):
            self.make(f"d{i}/a.jpg")
        calls = []
        r = self.scan(should_stop=lambda: calls.append(1) or len(calls) > 2)
        self.assertEqual(r.status, "stopped")
        self.assertIsNone(self.con.execute("SELECT scan_t FROM folders").fetchone()[0])
        self.assertEqual(self.scan().status, "ok")
        self.assertEqual(len(self.rows()), 5)

    def test_full_scan_removes_unseen_but_keeps_unreadable_dirs(self):
        self.make("a/x.jpg")
        self.make("a/b/y.jpg")
        self.scan()
        real = S._list_dir

        def failing(path):
            if path.endswith("a"):
                raise PermissionError(path)
            return real(path)

        S._list_dir = failing
        try:
            r = self.scan(full=True)
        finally:
            S._list_dir = real
        self.assertEqual((r.status, r.removed), ("ok", 0))
        self.assertEqual(len(self.rows()), 2)

    def test_non_ascii_names(self):
        self.make("Fotos été/Ünï 写真.jpg")
        self.scan()
        self.assertIn("Fotos été/Ünï 写真.jpg", self.rows())

    def test_symlinked_folder_is_not_followed(self):
        outside = self.root.parent / "outside"
        (outside).mkdir()
        (outside / "z.jpg").write_bytes(b"x")
        try:
            os.symlink(outside, self.root / "link", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks need privileges on this system")
        self.make("a.jpg")
        self.scan()
        self.assertEqual(set(self.rows()), {"a.jpg"})


    @unittest.skipUnless(os.name == "nt", "junctions are Windows only")
    def test_junction_is_not_followed(self):
        import subprocess
        outside = self.root.parent / "outside"
        outside.mkdir()
        (outside / "z.jpg").write_bytes(b"x")
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(self.root / "jct"), str(outside)],
                              capture_output=True)
        if made.returncode != 0:
            self.skipTest("mklink /J failed")
        (self.root / "loop").mkdir()
        subprocess.run(["cmd", "/c", "mklink", "/J", str(self.root / "loop" / "up"), str(self.root)],
                       capture_output=True)
        self.make("a.jpg")
        self.scan(full=True)
        self.assertEqual(set(self.rows()), {"a.jpg"})


class QuickScanTest(ScanCase):
    def setUp(self):
        super().setUp()
        for rel in ("a.jpg", "s1/b.jpg", "s2/c.jpg", "s2/deep/d.jpg"):
            self.make(rel)
        self.settle()
        self.assertTrue(self.scan().full)  # the first scan is always full
        self.settle()

    def listed(self, r):
        return r.dirs_listed

    def test_nothing_changed_lists_nothing(self):
        r = self.scan()
        self.assertEqual((r.full, r.dirs_listed, r.new, r.changed, r.removed), (False, 0, 0, 0, 0))

    def test_new_file_lists_only_its_folder(self):
        self.make("s1/new.jpg")
        r = self.scan()
        self.assertEqual((r.dirs_listed, r.new), (1, 1))
        self.assertIn("s1/new.jpg", self.rows())

    def test_new_folder_tree_is_listed_in_full(self):
        self.make("s3/x/y.jpg")
        self.make("s3/z.jpg")
        r = self.scan()
        self.assertEqual(r.new, 2)
        self.assertEqual(r.dirs_listed, 3)  # the root, s3, s3/x
        self.assertEqual(self.con.execute("SELECT count(*) FROM dirs").fetchone()[0], 6)

    def test_deleted_file_and_folder(self):
        (self.root / "s1" / "b.jpg").unlink()
        r = self.scan()
        self.assertEqual(r.removed, 1)
        for p in [self.root / "s2" / "deep" / "d.jpg", self.root / "s2" / "deep"]:
            p.unlink() if p.is_file() else p.rmdir()
        r = self.scan()
        self.assertEqual(r.removed, 1)
        self.assertEqual(self.con.execute("SELECT count(*) FROM dirs").fetchone()[0], 3)
        self.assertEqual(set(self.rows()), {"a.jpg", "s2/c.jpg"})

    def test_rename_is_a_remove_and_an_add(self):
        os.rename(self.root / "s1" / "b.jpg", self.root / "s1" / "b2.jpg")
        r = self.scan()
        self.assertEqual((r.new, r.removed), (1, 1))

    def test_edit_in_place_needs_a_full_scan(self):
        p = self.root / "s1" / "b.jpg"
        p.write_bytes(b"changed!")
        os.utime(p, (OLD + 9, OLD + 9))
        os.utime(self.root / "s1", (OLD, OLD))  # an in-place edit leaves the folder's time alone
        self.assertEqual(self.scan().changed, 0)
        self.assertEqual(self.scan(full=True).changed, 1)

    def test_fat_always_scans_in_full(self):
        self.assertTrue(self.scan(fat=True).full)

    def test_drive_vanishing_during_a_quick_scan_changes_nothing(self):
        import shutil
        shutil.rmtree(self.root)
        r = self.scan()
        self.assertEqual(r.status, "offline")
        self.assertEqual(len(self.rows()), 4)

    def test_rescan_fields(self):
        self.make("s1/new.jpg")
        r = self.scan(rescan=True)
        self.assertEqual(self.con.execute("SELECT rescan_new FROM folders").fetchone()[0], r.new)

    def test_changed_size_limit_applies_to_existing_files(self):
        self.con.execute("UPDATE files SET size = 5000 WHERE name = 'b.jpg'")
        n = S.apply_size_limits(self.db, S.Limits(photo=1000, video=10_000), NOW)
        self.assertEqual(n, 1)
        self.assertEqual(self.rows()["s1/b.jpg"][:2], (ST.SKIPPED, RE.TOO_LARGE))
        n = S.apply_size_limits(self.db, S.Limits(photo=9000, video=10_000), NOW)
        self.assertEqual(n, 1)
        self.assertEqual(self.rows()["s1/b.jpg"][:2], (ST.PENDING, None))


class TypeSettingTest(ScanCase):
    def setUp(self):
        super().setUp()
        self.make("a.jpg")
        self.make("c.mp4")
        self.make("d.mp4", size=500)
        self.scan()

    def test_turning_videos_off_skips_waiting_videos_and_turning_them_on_restores_them(self):
        n = S.apply_size_limits(self.db, S.Limits(videos=False), NOW)
        self.assertEqual(n, 2)
        got = self.rows()
        self.assertEqual(got["c.mp4"][:2], (ST.SKIPPED, RE.TYPE_OFF))
        self.assertEqual(got["a.jpg"][:2], (ST.PENDING, None))
        self.assertEqual(S.apply_size_limits(self.db, S.Limits(videos=False), NOW), 0)  # nothing more
        self.assertEqual(S.apply_size_limits(self.db, S.Limits(), NOW), 2)
        self.assertEqual(self.rows()["c.mp4"][:2], (ST.PENDING, None))

    def test_a_file_that_is_off_and_too_large_comes_back_only_as_far_as_the_limits_allow(self):
        S.apply_size_limits(self.db, S.Limits(video=100, videos=False), NOW)  # d.mp4 is off *and* over 100
        S.apply_size_limits(self.db, S.Limits(video=100), NOW)  # back on: c is fine, d is too large
        got = self.rows()
        self.assertEqual((got["c.mp4"][:2], got["d.mp4"][:2]), ((ST.PENDING, None), (ST.SKIPPED, RE.TOO_LARGE)))

    def test_a_too_large_file_stays_skipped_while_its_type_is_off(self):
        S.apply_size_limits(self.db, S.Limits(video=100), NOW)  # d.mp4 over the limit
        n = S.apply_size_limits(self.db, S.Limits(video=1000, videos=False), NOW)  # now fits, but videos are off
        self.assertEqual(self.rows()["d.mp4"][1], RE.TOO_LARGE)  # never became PENDING
        self.assertEqual(self.rows()["c.mp4"][:2], (ST.SKIPPED, RE.TYPE_OFF))
        self.assertEqual(n, 1)

    def test_files_being_uploaded_are_left_alone(self):
        self.con.execute("UPDATE files SET status = ? WHERE name = 'c.mp4'", (ST.UPLOADING,))
        S.apply_size_limits(self.db, S.Limits(videos=False), NOW)
        self.assertEqual(self.rows()["c.mp4"][0], ST.UPLOADING)

    def test_new_files_are_sorted_by_the_setting_during_a_scan(self):
        self.make("e.mp4")
        self.scan(full=True, limits=S.Limits(videos=False))
        self.assertEqual(self.rows()["e.mp4"][:2], (ST.SKIPPED, RE.TYPE_OFF))

    def test_the_settings_make_the_limits(self):
        class Fake(dict):
            get = dict.__getitem__
        L = S.Limits.from_settings(Fake(max_photo_mb=1, max_video_mb=2, upload_photos=False, upload_videos=True))
        self.assertEqual((L.photo, L.video, L.photos, L.videos), (1 << 20, 2 << 20, False, True))


class FolderTest(ScanCase):
    def test_nested_and_repeated_folders_are_refused(self):
        (self.root / "inner").mkdir()
        for path in (self.root, self.root / "inner", self.root.parent):
            with self.assertRaises(S.FolderError):
                S.add_folder(self.db, str(path), D.MODE.ONCE, NOW)
        with self.assertRaises(S.FolderError):
            S.add_folder(self.db, str(self.root / "nope"), D.MODE.ONCE, NOW)
        # a sibling whose name only starts the same is fine
        sib = self.root.parent / (self.root.name + "2")
        sib.mkdir()
        S.add_folder(self.db, str(sib), D.MODE.ONCE, NOW)

    def test_remove_folder_keeps_the_skip_log(self):
        self.make("a.jpg")
        self.make("b.cr2")
        self.scan()
        S.remove_folder(self.db, self.fid, NOW)
        self.assertEqual(self.con.execute("SELECT count(*) FROM files").fetchone()[0], 0)
        self.assertEqual(self.con.execute("SELECT count(*) FROM folders").fetchone()[0], 0)
        self.assertEqual(self.con.execute("SELECT path, reason FROM skip_archive").fetchall(),
                         [("b.cr2", RE.UNSUPPORTED)])
        self.assertTrue((self.root / "a.jpg").exists())  # nothing on disk is touched


class BigTest(ScanCase):
    def test_many_files_and_a_quick_rescan(self):
        for d in range(20):
            for i in range(50):
                self.make(f"d{d}/f{i}.jpg", size=1)
        self.settle()
        self.assertEqual(self.scan().new, 1000)
        self.settle()
        r = self.scan()
        self.assertEqual((r.dirs_listed, r.new), (0, 0))
        self.make("d7/more.jpg")
        r = self.scan()
        self.assertEqual((r.dirs_listed, r.new), (1, 1))
        self.assertEqual(D.folder_totals(self.db, self.fid)[(ST.PENDING, 0)][0], 1001)


if __name__ == "__main__":
    unittest.main()
