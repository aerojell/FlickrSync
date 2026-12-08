"""flickrsync.otherapps: other apps' deleted/edited lines, and FlickrSync's own presence."""
import gzip
import json
import tempfile
import unittest
from pathlib import Path

import support
from cedarwoodcommon import apps, files
from flickrsync import db as D
from flickrsync import otherapps as O
from flickrsync.catalog import Catalog

NOW = 1_800_000_000
NSID = "12345678@N00"


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.db = D.Database(self.dir / "data")
        self.addCleanup(self.db.close)
        self.cat = Catalog(self.db)
        self.cat.set_meta("full_read_t", NOW - 10)  # the library has been read: matching may start
        self.root = self.dir / "CedarwoodApps"
        self.apps = O.RemoteApps(self.db, self.cat, self.root, NSID)

    def app(self, name="Organizer", nsid=NSID, **extra):
        folder = self.root / name
        folder.mkdir(parents=True, exist_ok=True)
        obj = {"v": 1, "app": name, "version": "0.2.0", "writes": ["deleted"], "account_nsid": nsid, "updated_t": NOW}
        obj.update(extra)
        (folder / "app.json").write_text(json.dumps(obj))
        return folder

    def lines(self, folder, name, *recs, raw=()):
        with open(folder / name, "ab") as f:
            for r in recs:
                f.write(json.dumps(r).encode() + b"\n")
            for r in raw:
                f.write(r)

    def put(self, fid, **kw):
        d = {"id": fid, "uploaded": 5, "taken": "2020-01-01 10:00:00", "title": f"IMG_{fid}"}
        d.update(kw)
        self.cat.upsert(d, NOW)

    def ids(self, table):
        return [r[0] for r in self.db.con.execute(f"SELECT id FROM cat.{table} ORDER BY id")]


def deleted(fid, **kw):
    d = {"v": 1, "t": NOW - 100, "id": str(fid)}
    d.update(kw)
    return d


class DeletedTest(Base):
    def test_a_deleted_item_becomes_a_tombstone_named_after_the_app(self):
        self.put(10)
        self.put(11)
        f = self.app()
        self.lines(f, "deleted.jsonl", deleted(10, size=500, reason="duplicate"))
        (report,) = self.apps.poll(NOW)
        self.assertEqual((report.name, report.deleted, report.problem), ("Organizer", 1, None))
        self.assertEqual(self.ids("photos"), [11])
        row = self.db.con.execute("SELECT id, source, size, deleted_t, title FROM cat.tombstones").fetchone()
        self.assertEqual(tuple(row), (10, "app:Organizer", 500, NOW - 100, "IMG_10"))

    def test_an_item_the_catalog_never_saw_gets_a_tombstone_from_the_line(self):
        f = self.app()
        self.lines(f, "deleted.jsonl", deleted(99, media="video", taken="2019-06-02 14:03:11", w=1920, h=1080,
                                                format="MOV", title="Trip", sha1="ab" * 20))
        self.apps.poll(NOW)
        row = self.db.con.execute("SELECT media, taken, width, height, format, title, sha1, source "
                                  "FROM cat.tombstones WHERE id = 99").fetchone()
        self.assertEqual((row[0], row[1], row[2], row[3], row[5], row[6], row[7]),
                         (1, files.taken_to_seconds("2019-06-02 14:03:11"), 1920, 1080, "Trip", bytes.fromhex("ab" * 20),
                          "app:Organizer"))

    def test_a_bare_line_with_nothing_to_match_on_adds_nothing(self):
        f = self.app()
        self.lines(f, "deleted.jsonl", deleted(99))
        self.apps.poll(NOW)
        self.assertEqual(self.ids("tombstones"), [])

    def test_lines_are_read_once_and_new_lines_later(self):
        self.put(10)
        self.put(11)
        f = self.app()
        self.lines(f, "deleted.jsonl", deleted(10))
        self.apps.poll(NOW)
        self.assertFalse(self.apps.due(NOW + 60))
        self.assertTrue(self.apps.due(NOW + O.POLL_INTERVAL))
        self.lines(f, "deleted.jsonl", deleted(11))
        (report,) = self.apps.poll(NOW + O.POLL_INTERVAL)
        self.assertEqual(report.deleted, 2)
        self.assertEqual(self.ids("tombstones"), [10, 11])

    def test_nothing_is_read_before_the_library_has_been_read(self):
        self.cat.set_meta("full_read_t", 0)
        self.put(10)
        self.lines(self.app(), "deleted.jsonl", deleted(10))
        self.assertEqual(self.apps.poll(NOW), [])
        self.assertEqual(self.ids("photos"), [10])
        self.cat.set_meta("full_read_t", NOW)  # now it has: the same lines are still there to read
        self.apps.poll(NOW, force=True)
        self.assertEqual(self.ids("tombstones"), [10])

    def test_every_instance_file_month_file_and_gzip_is_read(self):
        for i in (10, 11, 12, 13):
            self.put(i)
        f = self.app()
        self.lines(f, "deleted-laptop.jsonl", deleted(10))
        self.lines(f, "deleted-2026-10.jsonl", deleted(11))
        (f / "deleted-2026-09.jsonl.gz").write_bytes(gzip.compress(json.dumps(deleted(12)).encode() + b"\n"))
        self.lines(f, "deleted [Conflict].jsonl", deleted(13))  # ignored
        self.apps.poll(NOW)
        self.assertEqual(self.ids("tombstones"), [10, 11, 12])

    def test_a_file_that_gets_gzipped_later_is_not_read_twice(self):
        self.put(10)
        self.put(11)
        f = self.app()
        self.lines(f, "deleted-2026-10.jsonl", deleted(10))
        self.apps.poll(NOW)
        text = (f / "deleted-2026-10.jsonl").read_bytes() + json.dumps(deleted(11)).encode() + b"\n"
        (f / "deleted-2026-10.jsonl").unlink()
        (f / "deleted-2026-10.jsonl.gz").write_bytes(gzip.compress(text))
        (report,) = self.apps.poll(NOW, force=True)
        self.assertEqual((report.deleted, self.ids("tombstones")), (2, [10, 11]))

    def test_bad_lines_are_counted_and_do_no_harm(self):
        self.put(10)
        f = self.app()
        self.lines(f, "deleted.jsonl", deleted(10), {"v": 1, "t": NOW},  # no id
                   {"v": 2, "t": NOW, "id": "5"},  # a newer major version
                   raw=[b"not json\n", b'{"v":1,"t":1,"id":"7"'])  # junk, then a line cut short
        (report,) = self.apps.poll(NOW)
        self.assertEqual((report.deleted, report.bad_lines), (1, 3))
        self.assertEqual(self.ids("tombstones"), [10])

    def test_a_line_cut_short_is_finished_by_the_next_read(self):
        f = self.app()
        self.lines(f, "deleted.jsonl", raw=[json.dumps(deleted(7, title="X")).encode()[:-1]])
        self.apps.poll(NOW)
        with open(f / "deleted.jsonl", "ab") as fh:
            fh.write(b"}\n")
        self.apps.poll(NOW, force=True)
        self.assertEqual(self.ids("tombstones"), [7])


class AppFilterTest(Base):
    def test_another_flickr_account_is_ignored_and_reported(self):
        self.put(10)
        self.lines(self.app(nsid="99999999@N00"), "deleted.jsonl", deleted(10))
        (report,) = self.apps.poll(NOW)
        self.assertIn("another Flickr account", report.problem)
        self.assertEqual(self.ids("tombstones"), [])

    def test_no_app_json_means_no_files_are_used(self):
        self.put(10)
        folder = self.root / "Mystery"
        folder.mkdir(parents=True)
        self.lines(folder, "deleted.jsonl", deleted(10))
        (report,) = self.apps.poll(NOW)
        self.assertEqual((report.name, report.problem), ("Mystery", "no usable app.json"))
        self.assertEqual(self.ids("tombstones"), [])

    def test_an_app_json_naming_another_app_is_not_used(self):
        folder = self.app("Organizer")
        (folder / "app.json").write_text(json.dumps({"v": 1, "app": "Someone", "version": "1", "account_nsid": NSID,
                                                      "updated_t": NOW}))
        self.lines(folder, "deleted.jsonl", deleted(10, title="x"))
        (report,) = self.apps.poll(NOW)
        self.assertIn("different app", report.problem)
        self.assertEqual(self.ids("tombstones"), [])

    def test_not_connected_to_flickr_yet(self):
        self.lines(self.app(), "deleted.jsonl", deleted(10, title="x"))
        waiting = O.RemoteApps(self.db, self.cat, self.root, None)
        (report,) = waiting.poll(NOW)
        self.assertIn("isn't connected", report.problem)
        self.assertEqual(self.ids("tombstones"), [])

    def test_flickrsync_s_own_folder_is_never_read_as_another_app(self):
        folder = self.app("FlickrSync")
        self.lines(folder, "deleted.jsonl", deleted(10, title="x"))
        self.assertEqual(self.apps.poll(NOW), [])

    def test_dashboard_links_and_version_are_reported(self):
        self.app(dashboard_url="http://localhost:8766", dashboard_item_url="http://localhost:8766/item/{id}")
        (report,) = self.apps.poll(NOW)
        self.assertEqual((report.version, report.dashboard_url, report.dashboard_item_url),
                         ("0.2.0", "http://localhost:8766", "http://localhost:8766/item/{id}"))

    def test_two_apps(self):
        self.put(10)
        self.put(11)
        self.lines(self.app("Aaa"), "deleted.jsonl", deleted(10))
        self.lines(self.app("Bbb"), "deleted.jsonl", deleted(11))
        self.assertEqual([(r.name, r.deleted) for r in self.apps.poll(NOW)], [("Aaa", 1), ("Bbb", 1)])
        self.assertEqual([r[0] for r in self.db.con.execute("SELECT source FROM cat.tombstones ORDER BY id")],
                         ["app:Aaa", "app:Bbb"])

    def test_nothing_in_the_apps_folder_is_ever_changed(self):
        f = self.app()
        self.lines(f, "deleted.jsonl", deleted(10, title="x"))
        before = {p: p.read_bytes() for p in f.iterdir()}
        self.apps.poll(NOW)
        self.assertEqual({p: p.read_bytes() for p in f.iterdir()}, before)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["Organizer"])


class EditedTest(Base):
    def test_the_old_value_becomes_an_alias(self):
        self.put(10, taken="2024-10-03 15:12:44")
        f = self.app()
        self.lines(f, "edited.jsonl",
                   {"v": 1, "t": NOW, "id": "10", "field": "taken", "old": "2024-10-03 09:12:44", "new": "2024-10-03 15:12:44"},
                   {"v": 1, "t": NOW, "id": "10", "field": "title", "old": "Old name", "new": "New name"},
                   {"v": 1, "t": NOW, "id": "10", "field": "tags", "old": "a", "new": "b"})  # not one we use
        (report,) = self.apps.poll(NOW)
        self.assertEqual((report.edited, report.bad_lines), (2, 1))
        rows = [tuple(r) for r in self.db.con.execute("SELECT id, taken, title FROM cat.aliases ORDER BY title")]
        self.assertEqual(rows, [(10, files.taken_to_seconds("2024-10-03 09:12:44"), None), (10, None, "Old name")])

    def test_repeating_a_line_adds_no_second_alias(self):
        f = self.app()
        edit = {"v": 1, "t": NOW, "id": "10", "field": "title", "old": "Old", "new": "New"}
        self.lines(f, "edited.jsonl", edit, edit)
        (report,) = self.apps.poll(NOW)
        self.assertEqual(report.edited, 1)


class PresenceTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def test_publish_spec_copies_only_when_it_changed(self):
        shared = self.dir / "shared"
        src = support.REPO / "spec" / "v1" / "FOR-OTHER-APPS.md"
        self.assertTrue(O.publish_spec(shared, src))
        copied = (shared / "FOR-OTHER-APPS.md").read_text(encoding="utf-8")
        for heading in ("## 10.", "## 11.", "## 12.", "## 13.", "## Change list"):  # one document, in order
            self.assertIn(heading, copied)
        self.assertLess(copied.index("## 12."), copied.index("## Change list"))
        self.assertNotIn("FOR-OTHER-APPS-LOCAL", copied)
        self.assertFalse(O.publish_spec(shared, src))

    def test_own_folder_has_app_json_and_status_json_only(self):
        local = self.dir / "CedarwoodApps-local"
        p = O.LocalPresence(local, "0.1.0", api_port=8765)
        p.announce(NOW)
        self.assertTrue(p.publish_status(NOW, busy_vols=["5A1B-3C2D"]))
        app, _ = files.read_json(local / "FlickrSync" / "app.json")
        self.assertEqual((app["app"], app["scope"], app["version"]), ("FlickrSync", "local", "0.1.0"))
        status = apps.read_status(local / "FlickrSync" / "status.json", NOW)
        self.assertEqual((status.busy_vols, status.fresh), (("5A1B-3C2D",), True))
        self.assertEqual(sorted(x.name for x in local.iterdir()), ["FlickrSync"])
        self.assertEqual(sorted(x.name for x in (local / "FlickrSync").iterdir()), ["app.json", "status.json"])

    def test_other_apps_see_flickrsync_in_the_local_exchange(self):
        local = self.dir / "CedarwoodApps-local"
        O.LocalPresence(local, "0.1.0").announce(NOW)
        self.assertEqual([a.name for a in apps.discover_apps(local)], ["FlickrSync"])


if __name__ == "__main__":
    unittest.main()
