"""Tags for Upload once folders (decision #112): stored, uploaded, kept in step between computers, marked when changed
elsewhere."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support  # noqa: F401

from test_backuptab import TabData
from test_jobs import JobsBase
from test_drives import Base as DrivesBase

from flickrsync import db as D
from flickrsync import config, drives, scanner, views

NOW = 1_800_000_000
DAY = 86400
VOL = "AAAA-BBBB"
O, W = D.MODE.ONCE, D.MODE.WATCHED


class StoreTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name).resolve()
        self.db = D.Database(self.dir / "data")
        self.addCleanup(self.db.close)
        self.once = self.dir / "once"
        self.once.mkdir()
        self.fid = scanner.add_folder(self.db, str(self.once), O, NOW, ["wedding", "2016"])

    def row(self):
        return self.db.con.execute("SELECT tags, tags_t, tags_news FROM folders WHERE id = ?", (self.fid,)).fetchone()

    def test_tags_are_stored_with_the_folder(self):
        tags, t, news = self.row()
        self.assertEqual((scanner.folder_tags(tags), t, news), (["wedding", "2016"], NOW, None))

    def test_only_upload_once_folders_have_tags_and_they_are_checked(self):
        w = self.dir / "w"
        w.mkdir()
        for mode, tags in ((W, ["a"]), (O, ["a", "a"]), (O, ["flickrsync:x"]), (O, ['a"b']), (O, ["x"] * 21)):
            with self.assertRaises(scanner.FolderError, msg=(mode, tags)):
                scanner.add_folder(self.db, str(w), mode, NOW, tags)
        wid = scanner.add_folder(self.db, str(w), W, NOW)
        with self.assertRaises(scanner.FolderError):
            scanner.set_folder_tags(self.db, wid, ["a"], NOW)
        self.assertEqual(self.db.con.execute("SELECT tags, tags_t FROM folders WHERE id = ?", (wid,)).fetchone(),
                         (None, None))

    def test_a_list_or_dict_among_the_tags_is_refused_not_a_crash(self):
        # ``set()`` of an unhashable item used to raise TypeError (from a peer's drives file or a request body)
        for bad in ([[1]], [{}], [["a"], ["a"]], ["a", 5], "a", None):
            self.assertFalse(config.valid_tags(bad), bad)
        self.assertTrue(config.valid_tags(["a", "b"]))
        self.assertTrue(config.valid_tags([]))

    def test_an_edit_is_stamped_after_the_tags_it_replaces_even_when_this_clock_is_behind(self):
        # another computer's clock ran a day fast: its tags carry a time in this computer's future
        scanner.apply_remote_tags(self.db, self.fid, ["fast"], NOW + 86400, "LAPTOP", NOW + 60)
        self.assertTrue(scanner.set_folder_tags(self.db, self.fid, ["mine"], NOW + 3600))
        tags, t, _news = self.row()
        self.assertEqual((scanner.folder_tags(tags), t), (["mine"], NOW + 86400 + 1))
        # on an ordinary clock the stamp is just the time of the edit
        scanner.set_folder_tags(self.db, self.fid, ["again"], NOW + 90000)
        self.assertEqual(self.row()[1], NOW + 90000)

    def test_no_tags_is_stored_as_nothing(self):
        other = self.dir / "o2"
        other.mkdir()
        fid = scanner.add_folder(self.db, str(other), O, NOW)
        self.assertEqual(self.db.con.execute("SELECT tags, tags_t FROM folders WHERE id = ?", (fid,)).fetchone(),
                         (None, None))

    def test_a_change_here_is_stamped_and_an_unchanged_save_is_not(self):
        self.assertFalse(scanner.set_folder_tags(self.db, self.fid, ["wedding", "2016"], NOW + 5))
        self.assertEqual(self.row()[1], NOW)
        self.assertTrue(scanner.set_folder_tags(self.db, self.fid, ["wedding"], NOW + 9))
        tags, t, news = self.row()
        self.assertEqual((scanner.folder_tags(tags), t), (["wedding"], NOW + 9))
        self.assertTrue(scanner.set_folder_tags(self.db, self.fid, [], NOW + 10))  # clearing is a change too
        self.assertEqual(self.row()[:2], (None, NOW + 10))

    def test_a_change_from_another_computer_is_marked_against_what_the_user_saw(self):
        scanner.apply_remote_tags(self.db, self.fid, ["wedding", "honeymoon"], NOW + 50, "LAPTOP", NOW + 60)
        tags, t, news = self.row()
        self.assertEqual((scanner.folder_tags(tags), t), (["wedding", "honeymoon"], NOW + 50))
        self.assertEqual(json.loads(news), {"seen": ["wedding", "2016"], "by": "LAPTOP", "t": NOW + 60})
        # a second change before the user looked keeps the same baseline
        scanner.apply_remote_tags(self.db, self.fid, ["wedding", "honeymoon", "cake"], NOW + 70, "LAPTOP", NOW + 80)
        self.assertEqual(json.loads(self.row()[2])["seen"], ["wedding", "2016"])
        # changed back to what the user saw: nothing to mark
        scanner.apply_remote_tags(self.db, self.fid, ["2016", "wedding"], NOW + 90, "LAPTOP", NOW + 100)
        self.assertIsNone(self.row()[2])

    def test_got_it_edit_and_time_clear_the_marks(self):
        scanner.apply_remote_tags(self.db, self.fid, ["x"], NOW + 50, "LAPTOP", NOW + 60)
        scanner.dismiss_tags_news(self.db, self.fid)
        self.assertIsNone(self.row()[2])
        scanner.apply_remote_tags(self.db, self.fid, ["y"], NOW + 70, "LAPTOP", NOW + 80)
        scanner.set_folder_tags(self.db, self.fid, ["mine"], NOW + 90)
        self.assertIsNone(self.row()[2])
        scanner.apply_remote_tags(self.db, self.fid, ["z"], NOW + 100, "LAPTOP", NOW + 110)
        self.assertEqual(scanner.expire_tags_news(self.db, NOW + 110 + 6 * DAY), 0)
        self.assertEqual(scanner.expire_tags_news(self.db, NOW + 110 + 7 * DAY), 1)
        self.assertIsNone(self.row()[2])
        self.assertEqual(scanner.folder_tags(self.row()[0]), ["z"])  # the tags stay; only the marks go

    def test_remote_tags_that_fail_the_check_are_ignored(self):
        self.assertFalse(scanner.apply_remote_tags(self.db, self.fid, ["flickrsync:sha1=x"], NOW + 5, "LAPTOP", NOW + 6))
        self.assertEqual(scanner.folder_tags(self.row()[0]), ["wedding", "2016"])

    def test_the_marks_for_the_page(self):
        scanner.apply_remote_tags(self.db, self.fid, ["wedding", "cake"], NOW + 50, "LAPTOP", NOW + 60)
        tags, _t, news = self.row()
        got = views._tags_news(scanner.folder_tags(tags), news, NOW + 70)
        self.assertEqual(got, {"by": "LAPTOP", "t": NOW + 60, "added": ["cake"], "removed": ["2016"]})
        self.assertIsNone(views._tags_news(scanner.folder_tags(tags), news, NOW + 60 + 7 * DAY))
        self.assertIsNone(views._tags_news([], None, NOW))


class KnownDrivesTagsTest(DrivesBase):
    def kd(self, cid):
        return drives.KnownDrives(self.shared, cid)

    def test_tags_are_written_only_when_they_change(self):
        a = self.kd("aaaaaa")
        self.assertTrue(a.add_folder(VOL, "Photos", O, NOW, ["x"], NOW))
        self.assertFalse(a.add_folder(VOL, "Photos", O, NOW + 1, ["x"], NOW))
        self.assertTrue(a.add_folder(VOL, "Photos", O, NOW + 2, ["y"], NOW + 2))
        self.assertTrue(a.add_folder(VOL, "Photos", O, NOW + 3, [], NOW + 3))  # cleared
        self.assertFalse(a.add_folder(VOL, "Photos", O, NOW + 4))  # a caller that doesn't track tags changes nothing
        f = a.mine()[VOL].folders["Photos"]
        self.assertEqual((f.tags, f.tags_t), ([], NOW + 3))
        with self.assertRaises(ValueError):
            a.add_folder(VOL, "Photos", O, NOW, ["flickrsync:x"], NOW)

    def test_a_later_line_without_tags_keeps_them(self):
        a = self.kd("aaaaaa")
        a.add_folder(VOL, "Photos", O, NOW, ["x"], NOW)
        a.add_folder(VOL, "Photos", W, NOW + 1)  # a mode change by a caller that doesn't track tags
        self.assertEqual(a.mine()[VOL].folders["Photos"].tags, ["x"])

    def test_the_newest_change_wins_and_a_tie_goes_to_the_higher_id(self):
        a, b, c = self.kd("aaaaaa"), self.kd("bbbbbb"), self.kd("cccccc")
        a.add_folder(VOL, "Photos", O, NOW, ["from a"], NOW + 10)
        b.add_folder(VOL, "Photos", O, NOW, ["from b"], NOW + 20)
        f = c.others()[VOL].folders["Photos"]
        self.assertEqual((f.tags, f.tags_t, f.tags_by), (["from b"], NOW + 20, "bbbbbb"))
        a.add_folder(VOL, "Photos", O, NOW, ["tie a"], NOW + 20)
        self.assertEqual(c.others()[VOL].folders["Photos"].tags_by, "bbbbbb")  # same time: the higher ID

    def test_a_suggestion_carries_the_tags(self):
        a, b = self.kd("aaaaaa"), self.kd("bbbbbb")
        a.add_folder(VOL, "Photos", O, NOW, ["wedding"], NOW)
        self.assertEqual(b.suggestions(VOL)[0].tags, ["wedding"])

    def test_bad_tags_in_another_computers_file_are_ignored(self):
        a = self.kd("aaaaaa")
        a.add_folder(VOL, "Photos", O, NOW)
        from cedarwoodcommon import files as F
        F.append_jsonl(a.path, {"v": 1, "t": NOW, "e": "folder", "vol": VOL, "path": "Photos", "mode": "once",
                                "tags": ["flickrsync:sha1=x"], "tags_t": NOW + 5})
        F.append_jsonl(a.path, {"v": 1, "t": NOW, "e": "folder", "vol": VOL, "path": "Photos", "mode": "once",
                                "tags": "x", "tags_t": NOW + 6})
        self.assertEqual(self.kd("bbbbbb").others()[VOL].folders["Photos"].tags_t, None)

    def test_a_rewrite_keeps_the_tags(self):
        a = self.kd("aaaaaa")
        a.add_folder(VOL, "Photos", O, NOW, ["x"], NOW)
        for i in range(30):
            a.add_folder(VOL, "Photos", O if i % 2 else W, NOW + i, ["x"], NOW)
        self.assertTrue(a.compact(NOW + 100))
        f = a.mine()[VOL].folders["Photos"]
        self.assertEqual((f.tags, f.tags_t), (["x"], NOW))


class SyncJobTest(JobsBase):
    def prepare(self):
        s = self.build()
        fid = self.add_folder(O)
        self.make("a.jpg")
        self.tick("watcher")
        self.database.con.execute("UPDATE folders SET vol = ?", (VOL,))
        self.database.con.commit()
        info = mock.Mock(mount=str(self.tmp), label="Archive", removable=True)
        return s, fid, info

    def run_job(self, s, info, at):
        with mock.patch.object(s, "is_removable", return_value=True), mock.patch.object(s, "volume_for", return_value=info):
            s.jobs.drives(at)

    def theirs(self, s, tags, tags_t, who="bbbbbb"):
        k = drives.KnownDrives(s.shared, who)
        k.note_drive(VOL, "Archive", NOW)
        k.add_folder(VOL, "photos", O, NOW, tags, tags_t)

    def row(self, fid):
        return self.database.con.execute("SELECT tags, tags_t, tags_news FROM folders WHERE id = ?", (fid,)).fetchone()

    def test_my_tags_are_shared_and_nothing_more_is_written_when_nothing_changed(self):
        s, fid, info = self.prepare()
        scanner.set_folder_tags(self.database, fid, ["x"], NOW + 5)
        self.run_job(s, info, NOW + 10)
        f = drives.KnownDrives(s.shared, s.me).mine()[VOL].folders["photos"]
        self.assertEqual((f.tags, f.tags_t), (["x"], NOW + 5))
        path = s.shared / "drives" / f"{s.me}.jsonl"
        size = path.stat().st_size
        self.run_job(s, info, NOW + 700)
        self.assertEqual(path.stat().st_size, size)

    def test_a_later_change_on_another_computer_is_taken_and_marked(self):
        s, fid, info = self.prepare()
        scanner.set_folder_tags(self.database, fid, ["x"], NOW + 5)
        self.run_job(s, info, NOW + 10)
        self.theirs(s, ["x", "y"], NOW + 50)
        self.run_job(s, info, NOW + 60)
        tags, t, news = self.row(fid)
        self.assertEqual((scanner.folder_tags(tags), t), (["x", "y"], NOW + 50))
        self.assertEqual(json.loads(news)["seen"], ["x"])
        mine = drives.KnownDrives(s.shared, s.me).mine()[VOL].folders["photos"]
        self.assertEqual((mine.tags, mine.tags_t), (["x", "y"], NOW + 50))  # passed on with their time, not a new one
        size = (s.shared / "drives" / f"{s.me}.jsonl").stat().st_size
        self.run_job(s, info, NOW + 700)  # and it does not bounce back and forth
        self.assertEqual((s.shared / "drives" / f"{s.me}.jsonl").stat().st_size, size)
        self.assertEqual(self.row(fid)[1], NOW + 50)

    def test_an_older_change_elsewhere_is_not_taken(self):
        s, fid, info = self.prepare()
        scanner.set_folder_tags(self.database, fid, ["mine"], NOW + 100)
        self.theirs(s, ["old"], NOW + 50)
        self.run_job(s, info, NOW + 110)
        self.assertEqual(scanner.folder_tags(self.row(fid)[0]), ["mine"])
        self.assertIsNone(self.row(fid)[2])

    def test_clearing_the_tags_elsewhere_reaches_here(self):
        s, fid, info = self.prepare()
        scanner.set_folder_tags(self.database, fid, ["x"], NOW + 5)
        self.run_job(s, info, NOW + 10)
        self.theirs(s, [], NOW + 50)
        self.run_job(s, info, NOW + 60)
        self.assertEqual(self.row(fid)[:2], (None, NOW + 50))
        shown = next(f for f in views.folders_section(s) if f["id"] == fid)
        self.assertEqual(shown["tags"], [])
        self.assertEqual(shown["tags_news"]["removed"], ["x"])

    def test_a_watched_folder_takes_nothing_and_the_page_says_whether_tags_are_shared(self):
        s, fid, info = self.prepare()
        self.assertFalse(next(f for f in views.folders_section(s) if f["id"] == fid)["tags_shared"])  # not seen yet
        self.run_job(s, info, NOW + 10)
        self.assertTrue(next(f for f in views.folders_section(s) if f["id"] == fid)["tags_shared"])
        self.database.con.execute("UPDATE folders SET mode = ?", (W,))
        self.theirs(s, ["z"], NOW + 50)
        self.run_job(s, info, NOW + 60)
        self.assertIsNone(self.row(fid)[0])
        shown = next(f for f in views.folders_section(s) if f["id"] == fid)
        self.assertEqual((shown["tags"], shown["tags_shared"], shown["tags_news"]), ([], False, None))


class RoutesTest(TabData):
    def setUp(self):
        super().setUp()
        self.pics = Path(self.tmp) / "pics"
        self.pics.mkdir()

    def shown(self, fid):
        return next(f for f in views.folders_section(self.svc) if f["id"] == fid)

    def test_add_with_tags_edit_and_got_it(self):
        status, body = self.call("POST", "/api/folders/add", {"path": str(self.pics), "mode": "once",
                                                              "tags": ["wedding", "2016"]})
        self.assertEqual(status, 200)
        fid = body["id"]
        self.assertEqual(self.shown(fid)["tags"], ["wedding", "2016"])
        self.assertEqual(self.call("POST", "/api/folders/tags", {"id": fid, "tags": ["cake"]}), (200, {"ok": True, "changed": True}))
        self.assertEqual(self.call("POST", "/api/folders/tags", {"id": fid, "tags": ["cake"]}), (200, {"ok": True, "changed": False}))
        self.assertEqual(self.shown(fid)["tags"], ["cake"])
        scanner.apply_remote_tags(self.svc.db, fid, ["cake", "cheese"], NOW, "LAPTOP", int(self.svc.clock()))
        self.assertEqual(self.shown(fid)["tags_news"]["added"], ["cheese"])
        self.assertEqual(self.call("POST", "/api/folders/tags-seen", {"id": fid})[0], 200)
        self.assertIsNone(self.shown(fid)["tags_news"])

    def test_bad_requests(self):
        for body in ({"path": str(self.pics), "mode": "watched", "tags": ["a"]},
                     {"path": str(self.pics), "mode": "once", "tags": ["flickrsync:x"]},
                     {"path": str(self.pics), "mode": "once", "tags": "a"}):
            self.assertEqual(self.call("POST", "/api/folders/add", body)[0], 400, body)
        fid = self.call("POST", "/api/folders/add", {"path": str(self.pics), "mode": "once"})[1]["id"]
        for body in ({}, {"id": fid}, {"id": fid, "tags": "a"}, {"id": fid, "tags": ["a", "a"]}, {"id": 999, "tags": ["a"]}):
            self.assertEqual(self.call("POST", "/api/folders/tags", body)[0], 400, body)
        self.assertEqual(self.shown(fid)["tags"], [])


if __name__ == "__main__":
    unittest.main()
