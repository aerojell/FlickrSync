"""flickrsync.drives: known drives shared between computers, and drive file lists."""
import os
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401
from cedarwoodcommon import files as F
from flickrsync import db as D
from flickrsync import drives as V
from flickrsync import scanner as S

NOW = 1_800_000_000
VOL = "5A1B-3C2D"
MTIME = 1_700_000_000
W, O = D.MODE.WATCHED, D.MODE.ONCE


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name).resolve()
        self.root = self.dir / "FlickrSync"
        self.shared = self.root / "shared"


class KnownDrivesTest(Base):
    def kd(self, cid):
        return V.KnownDrives(self.shared, cid)

    def test_only_changes_are_written(self):
        a = self.kd("aaaaaa")
        self.assertTrue(a.note_drive(VOL, "Archive", NOW))
        self.assertFalse(a.note_drive(VOL, "Archive", NOW + 1))
        self.assertTrue(a.add_folder(VOL, "Photos", O, NOW))
        self.assertFalse(a.add_folder(VOL, "Photos", O, NOW + 1))
        self.assertTrue(a.add_folder(VOL, "Photos", W, NOW + 2))  # switched kind
        self.assertEqual(len(F.JsonlCursor().read_all(a.path)), 3)

    def test_paths_are_from_the_volume_root_and_checked(self):
        a = self.kd("aaaaaa")
        for bad in ("../x", "/abs", "a\\b", "a//b"):
            with self.assertRaises(ValueError):
                a.add_folder(VOL, bad, W, NOW)
        self.assertTrue(a.add_folder(VOL, "", W, NOW))  # the volume's root itself

    def test_another_computer_is_offered_the_folders_it_doesnt_have(self):
        a, b = self.kd("aaaaaa"), self.kd("bbbbbb")
        a.note_drive(VOL, "Archive", NOW)
        a.add_folder(VOL, "Photos", O, NOW)
        a.add_folder(VOL, "Phone", W, NOW)
        b.add_folder(VOL, "Phone", W, NOW)
        self.assertEqual([f.path for f in b.suggestions(VOL)], ["Photos"])
        self.assertEqual(b.suggestions("OTHER"), [])
        self.assertEqual(b.others()[VOL].label, "Archive")
        self.assertEqual(a.suggestions(VOL)[0:0], [])

    def test_upload_once_results_travel_with_the_folder(self):
        a, b = self.kd("aaaaaa"), self.kd("bbbbbb")
        a.add_folder(VOL, "Photos", O, NOW)
        self.assertTrue(a.record_result(VOL, "Photos", NOW + 100, completed_t=NOW + 50))
        self.assertTrue(a.record_result(VOL, "Photos", NOW + 200, rescan_t=NOW + 150, rescan_new=12))
        (f,) = b.suggestions(VOL)
        self.assertEqual((f.mode, f.completed_t, f.rescan_t, f.rescan_new, f.computers), (O, NOW + 50, NOW + 150, 12, ["aaaaaa"]))
        self.assertFalse(a.record_result(VOL, "Unknown", NOW, completed_t=1))

    def test_a_removed_folder_is_no_longer_suggested(self):
        a, b = self.kd("aaaaaa"), self.kd("bbbbbb")
        a.add_folder(VOL, "Photos", W, NOW)
        self.assertTrue(a.remove_folder(VOL, "Photos", NOW + 1))
        self.assertEqual(b.suggestions(VOL), [])
        self.assertFalse(a.remove_folder(VOL, "Photos", NOW + 2))

    def test_the_most_advanced_result_wins_when_two_computers_know_a_folder(self):
        a, b, c = self.kd("aaaaaa"), self.kd("bbbbbb"), self.kd("cccccc")
        for k in (a, b):
            k.add_folder(VOL, "Photos", O, NOW)
        a.record_result(VOL, "Photos", NOW, completed_t=NOW + 10)
        b.record_result(VOL, "Photos", NOW, completed_t=NOW + 99)
        (f,) = c.suggestions(VOL)
        self.assertEqual((f.completed_t, sorted(f.computers)), (NOW + 99, ["aaaaaa", "bbbbbb"]))

    def test_the_file_is_rewritten_once_over_half_is_outdated(self):
        a = self.kd("aaaaaa")
        a.add_folder(VOL, "Photos", O, NOW)
        for i in range(30):
            a.record_result(VOL, "Photos", NOW + i, rescan_t=NOW + i, rescan_new=i)
        self.assertEqual(len(F.JsonlCursor().read_all(a.path)), 31)
        before = a.mine()
        self.assertTrue(a.compact(NOW + 100))
        self.assertLess(len(F.JsonlCursor().read_all(a.path)), 5)
        after = a.mine()
        self.assertEqual({p: (f.mode, f.rescan_t, f.rescan_new) for p, f in after[VOL].folders.items()},
                         {p: (f.mode, f.rescan_t, f.rescan_new) for p, f in before[VOL].folders.items()})
        self.assertFalse(a.compact(NOW + 101))  # nothing outdated now

    def test_bad_lines_and_other_files_are_ignored(self):
        b = self.kd("bbbbbb")
        d = self.shared / "drives"
        d.mkdir(parents=True)
        (d / "aaaaaa.jsonl").write_bytes(
            b'garbage\n{"v":1,"e":"folder","vol":"X","path":"../up","mode":"watched"}\n'
            b'{"v":1,"e":"folder","vol":"X","path":"ok","mode":"weird"}\n'
            b'{"v":1,"e":"folder","vol":"X","path":"good","mode":"once"}\n{"v":1,"e":"fol')
        (d / "cccccc [Conflict].jsonl").write_text('{"v":1,"e":"folder","vol":"Y","path":"z","mode":"once"}\n')
        self.assertEqual([f.path for f in b.suggestions("X")], ["good"])
        self.assertEqual(b.suggestions("Y"), [])


class IndexBase(Base):
    def setUp(self):
        super().setUp()
        self.drive = self.dir / "drive"
        self.lib = self.drive / "Photos"
        self.lib.mkdir(parents=True)
        self.db = D.Database(self.dir / "data")
        self.addCleanup(self.db.close)
        self.folder = S.add_folder(self.db, str(self.lib), D.MODE.WATCHED, NOW)
        self.db.con.execute("UPDATE folders SET vol = ?", (VOL,))  # pretend it's the removable drive
        self.ix = V.DriveIndexes(self.root, "aaaaaa", self.dir / "work")

    def make(self, rel, data=b"x" * 10, mtime=MTIME):
        p = self.drive.joinpath(*rel.split("/"))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        os.utime(p, (mtime, mtime))

    def scan(self, db=None, folder=None):
        S.scan_folder(db or self.db, folder or self.folder, full=True, now=NOW + 10_000)


class DriveIndexTest(IndexBase):
    def fill(self):
        self.make("Photos/2023/a.jpg")
        self.make("Photos/2023/b.mp4", b"y" * 20)
        self.make("Photos/c.cr2", b"r" * 5)  # RAW: listed as "other", never uploaded
        self.scan()
        self.db.con.execute("UPDATE files SET taken = 1000, width = 40, height = 30, sha1 = x'" + "ab" * 20 +
                            "' WHERE name = 'a.jpg'")

    def test_the_list_has_the_spec_format(self):
        self.fill()
        n = self.ix.write(self.db, VOL, "Archive", {self.folder: "Photos"}, NOW)
        self.assertEqual(n, 3)
        with self.ix.open(self.ix.mine(VOL)) as con:
            self.assertEqual(dict(con.execute("SELECT key, value FROM meta")),
                             {"vol": VOL, "label": "Archive", "written_by": "aaaaaa", "written_t": str(NOW)})
            rows = {r[0]: r[1:] for r in con.execute("SELECT path, size, mtime, kind, taken, width, height, sha1 FROM files")}
        self.assertEqual(rows["Photos/2023/a.jpg"], (10, MTIME, 0, 1000, 40, 30, bytes.fromhex("ab" * 20)))
        self.assertEqual(rows["Photos/2023/b.mp4"][2], 1)
        self.assertEqual(rows["Photos/c.cr2"][2], 2)

    def test_written_only_when_files_changed_and_not_more_than_weekly(self):
        self.fill()
        self.assertTrue(self.ix.write_due(self.db, VOL, NOW))
        self.ix.write(self.db, VOL, "Archive", {self.folder: "Photos"}, NOW)
        self.assertFalse(self.ix.write_due(self.db, VOL, NOW + 10 ** 6))  # nothing changed: no Drive traffic at all
        self.make("Photos/2023/new.jpg")
        self.scan()
        self.assertFalse(self.ix.write_due(self.db, VOL, NOW + 3600))  # changed, but written an hour ago
        self.assertFalse(self.ix.write_due(self.db, VOL, NOW + 6 * 86_400))  # still inside the week
        self.assertTrue(self.ix.write_due(self.db, VOL, NOW + 7 * 86_400))
        self.assertTrue(self.ix.write_due(self.db, VOL, NOW + 3600, unplugging=True))  # once more at unplug

    def test_an_empty_drive_has_nothing_to_write(self):
        self.assertFalse(self.ix.write_due(self.db, VOL, NOW))

    def test_not_written_if_another_computers_copy_is_newer(self):
        self.fill()
        other = V.DriveIndexes(self.root, "bbbbbb", self.dir / "work2")
        other.mine(VOL).parent.mkdir(parents=True)
        other.mine(VOL).write_bytes(b"x")
        os.utime(other.mine(VOL), (NOW + 10 ** 6, NOW + 10 ** 6))  # written after our last scan
        self.assertFalse(self.ix.write_due(self.db, VOL, NOW))
        os.utime(other.mine(VOL), (1, 1))  # an old copy: ours is the newer
        self.assertTrue(self.ix.write_due(self.db, VOL, NOW))

    def test_one_current_copy_per_drive(self):
        self.fill()
        self.ix.write(self.db, VOL, "Archive", {self.folder: "Photos"}, NOW)
        self.assertFalse(self.ix.drop_superseded(VOL))
        other = V.DriveIndexes(self.root, "bbbbbb", self.dir / "work2")
        other.mine(VOL).write_bytes(b"x")
        mine = self.ix.mine(VOL)
        os.utime(other.mine(VOL), (mine.stat().st_mtime + 100,) * 2)
        self.assertEqual(self.ix.newest(VOL), other.mine(VOL))
        self.assertTrue(self.ix.drop_superseded(VOL))
        self.assertFalse(mine.exists())

    def test_nothing_is_left_in_the_work_folder(self):
        self.fill()
        self.ix.write(self.db, VOL, "Archive", {self.folder: "Photos"}, NOW)
        with self.ix.open(self.ix.mine(VOL)):
            pass
        self.assertEqual(os.listdir(self.dir / "work"), [])

    def test_a_damaged_or_foreign_file_is_refused(self):
        self.ix.mine(VOL).parent.mkdir(parents=True)
        self.ix.mine(VOL).write_bytes(b"not gzip")
        with self.assertRaises(ValueError):
            with self.ix.open(self.ix.mine(VOL)):
                pass
        import gzip
        good = gzip.compress(bytes(range(256)) * 400)  # a valid header, then corrupt data
        self.ix.mine(VOL).write_bytes(good[:20] + bytes(b ^ 0xFF for b in good[20:60]) + good[60:])
        with self.assertRaises(ValueError):
            with self.ix.open(self.ix.mine(VOL)):
                pass


class PrefillTest(IndexBase):
    def test_a_drive_moved_to_another_computer_starts_with_the_other_computers_knowledge(self):
        self.make("Photos/2023/a.jpg")
        self.make("Photos/2023/b.jpg", b"z" * 33)
        self.scan()
        self.db.con.execute("UPDATE files SET taken = 1000, width = 40, height = 30, sha1 = x'" + "cd" * 20 + "'")
        self.ix.write(self.db, VOL, "Archive", {self.folder: "Photos"}, NOW)
        # another computer: same drive, different folder path as seen there, never scanned
        db2 = D.Database(self.dir / "data2")
        self.addCleanup(db2.close)
        f2 = S.add_folder(db2, str(self.lib), D.MODE.WATCHED, NOW)
        self.make("Photos/2023/b.jpg", b"w" * 33)  # b changed in the meantime: same size, new time
        os.utime(self.lib / "2023" / "b.jpg", (MTIME + 7, MTIME + 7))
        with self.ix.open(self.ix.mine(VOL)) as con:
            self.assertEqual(V.prefill(db2, f2, "Photos", con, NOW), 2)
            self.assertEqual(V.prefill(db2, f2, "Photos", con, NOW), 0)  # nothing more to add
        S.scan_folder(db2, f2, full=True, now=NOW + 10_000)
        rows = {r[0]: r[1:] for r in db2.con.execute(
            "SELECT name, taken, width, sha1, status FROM files")}
        self.assertEqual(rows["a.jpg"], (1000, 40, bytes.fromhex("cd" * 20), D.STATUS.PENDING))  # kept: nothing re-read
        self.assertEqual(rows["b.jpg"][0:3], (None, None, None))  # changed on disk: treated as new
        self.assertEqual(db2.con.execute("SELECT count(*) FROM files").fetchone()[0], 2)

    def test_prefilled_files_are_sorted_with_this_computers_limits(self):
        self.make("Photos/ok.jpg")
        self.make("Photos/big.jpg", b"x" * 100)
        self.make("Photos/empty.jpg", b"")
        self.make("Photos/clip.mp4", b"v" * 50)
        self.scan()  # the other computer allowed everything it saw, or skipped some of it
        self.ix.write(self.db, VOL, "Archive", {self.folder: "Photos"}, NOW)
        db2 = D.Database(self.dir / "data2")
        self.addCleanup(db2.close)
        f2 = S.add_folder(db2, str(self.lib), D.MODE.WATCHED, NOW)
        with self.ix.open(self.ix.mine(VOL)) as con:
            V.prefill(db2, f2, "Photos", con, NOW, S.Limits(photo=60, video=1 << 20, videos=False))
        got = {r[0]: r[1:] for r in db2.con.execute("SELECT name, status, reason FROM files")}
        ST, RE = D.STATUS, D.REASON
        self.assertEqual(got, {"ok.jpg": (ST.PENDING, None), "big.jpg": (ST.SKIPPED, RE.TOO_LARGE),
                               "empty.jpg": (ST.SKIPPED, RE.EMPTY), "clip.mp4": (ST.SKIPPED, RE.TYPE_OFF)})

    def test_only_a_never_scanned_folder_is_prefilled(self):
        self.make("Photos/a.jpg")
        self.scan()
        self.ix.write(self.db, VOL, "Archive", {self.folder: "Photos"}, NOW)
        with self.ix.open(self.ix.mine(VOL)) as con:
            self.assertEqual(V.prefill(self.db, self.folder, "Photos", con, NOW), 0)

    def test_only_files_under_the_folder_are_taken(self):
        self.make("Photos/a.jpg")
        self.make("Other/b.jpg")
        self.scan()
        other = S.add_folder(self.db, str(self.drive / "Other"), D.MODE.WATCHED, NOW)
        self.db.con.execute("UPDATE folders SET vol = ?", (VOL,))
        self.scan(folder=other)
        self.ix.write(self.db, VOL, "Archive", {self.folder: "Photos", other: "Other"}, NOW)
        db2 = D.Database(self.dir / "data2")
        self.addCleanup(db2.close)
        f2 = S.add_folder(db2, str(self.lib), D.MODE.WATCHED, NOW)
        with self.ix.open(self.ix.mine(VOL)) as con:
            self.assertEqual(V.prefill(db2, f2, "Photos", con, NOW), 1)


if __name__ == "__main__":
    unittest.main()
