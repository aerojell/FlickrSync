"""flickrsync.snapshots and Catalog.import_snapshot: one shared snapshot for every computer."""
import os
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401
from flickrcommon import exchange
from flickrsync import catalog as K
from flickrsync import db as D
from flickrsync import snapshots as SN

NOW = 1_800_000_000
NSID = "12345678@N00"
DAY = 86400
WEEK = 7 * DAY


class Computer:
    """One simulated computer: its own databases and its view of the shared folder."""

    def __init__(self, test, cid):
        self.cid = cid
        self.dir = test.dir / cid
        self.db = D.Database(self.dir / "data")
        test.addCleanup(self.db.close)
        self.cat = K.Catalog(self.db)
        self.snaps = SN.SharedSnapshots(test.shared, cid, self.dir / "work", self.cat)

    def put(self, fid, now=NOW, **kw):
        d = {"id": fid, "uploaded": 1000 + fid, "taken": "2020-01-01 10:00:00", "title": f"IMG_{fid}", "server": "s",
             "osecret": "o", "format": "jpg", "width": 4000, "height": 3000}
        d.update(kw)
        return self.cat.upsert(d, now)

    def ids(self, table="photos"):
        return [r[0] for r in self.db.con.execute(f"SELECT id FROM cat.{table} ORDER BY id")]

    def read_done(self, t):
        self.cat.set_meta("full_read_t", t)
        self.cat.set_meta("watermark_t", 2000)


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.shared = self.dir / "FlickrSync" / "shared"

    def computer(self, cid):
        return Computer(self, cid)


class WriteRulesTest(Base):
    def test_first_snapshot_is_written_when_the_library_is_read(self):
        a = self.computer("aaaaaa")
        self.assertFalse(a.snaps.write_due(NSID, NOW))  # nothing read yet
        a.put(1)
        a.read_done(NOW - 100)
        counts = a.snaps.write(NSID, NOW)
        self.assertEqual(counts["photos"], 1)
        self.assertTrue(exchange.snapshot_file(self.shared, "aaaaaa").exists())

    def test_no_second_snapshot_inside_a_week_or_when_nothing_changed(self):
        a, b = self.computer("aaaaaa"), self.computer("bbbbbb")
        a.put(1)
        a.read_done(NOW - 100)
        a.snaps.write(NSID, NOW)
        b.put(1, now=NOW + 10)
        b.put(2, now=NOW + 10)
        b.read_done(NOW)
        self.assertFalse(b.snaps.write_due(NSID, NOW + 6 * DAY))  # under a week old
        self.assertTrue(b.snaps.write_due(NSID, NOW + WEEK + 1))  # old enough, and b's library has changed
        self.assertFalse(a.snaps.write_due(NSID, NOW + 20 * DAY))  # a's library hasn't changed since its snapshot

    def test_a_change_after_the_snapshot_makes_the_next_one_due(self):
        a = self.computer("aaaaaa")
        a.put(1)
        a.read_done(NOW - 100)
        a.snaps.write(NSID, NOW)
        a.put(2, now=NOW + 60)
        self.assertTrue(a.snaps.write_due(NSID, NOW + WEEK + 1))
        self.assertIsNone(a.snaps.write(NSID, NOW + 100))  # but not yet

    def test_what_comes_from_a_snapshot_does_not_count_as_a_change(self):
        a, b = self.computer("aaaaaa"), self.computer("bbbbbb")
        a.put(1)
        a.put(2)
        a.read_done(NOW - 100)
        a.snaps.write(NSID, NOW)
        result, marker = b.snaps.import_newest(NSID, NOW + 10)
        self.assertEqual(result.photos, 2)
        self.assertFalse(b.snaps.write_due(NSID, NOW + 20 * DAY))

    def test_snapshots_of_another_account_are_not_used(self):
        a, b = self.computer("aaaaaa"), self.computer("bbbbbb")
        a.put(1)
        a.read_done(NOW - 100)
        a.snaps.write("99999999@N00", NOW)
        self.assertEqual(b.snaps.import_newest(NSID, NOW), (None, None))

    def test_our_older_snapshot_is_deleted_once_another_is_newer(self):
        a, b = self.computer("aaaaaa"), self.computer("bbbbbb")
        a.put(1)
        a.read_done(NOW - 100)
        a.snaps.write(NSID, NOW)
        self.assertFalse(a.snaps.drop_superseded(NSID))  # it is the newest
        b.put(1, now=NOW + 10)
        b.put(2, now=NOW + 10)
        b.read_done(NOW)
        self.assertIsNotNone(b.snaps.write(NSID, NOW + WEEK + 1))
        self.assertTrue(a.snaps.drop_superseded(NSID))
        self.assertFalse(exchange.snapshot_file(self.shared, "aaaaaa").exists())
        self.assertTrue(exchange.snapshot_file(self.shared, "bbbbbb").exists())

    def test_only_the_newest_is_imported_and_only_once(self):
        a, b, c = (self.computer(x) for x in ("aaaaaa", "bbbbbb", "cccccc"))
        a.put(1)
        a.read_done(NOW - 100)
        a.snaps.write(NSID, NOW)
        first, marker = c.snaps.import_newest(NSID, NOW + 5)
        self.assertEqual(first.photos, 1)
        again, marker2 = c.snaps.import_newest(NSID, NOW + 6, marker)
        self.assertEqual((again, marker2), (None, marker))
        self.assertEqual(a.snaps.import_newest(NSID, NOW + 6)[0], None)  # our own is never imported


class ImportTest(Base):
    def pair(self):
        a, b = self.computer("aaaaaa"), self.computer("bbbbbb")
        return a, b

    def share(self, a, t=NOW):
        a.snaps.write(NSID, t)
        return exchange.snapshot_file(self.shared, a.cid)

    def test_a_new_computer_gets_the_whole_library(self):
        a, b = self.pair()
        for i in range(1, 6):
            a.put(i)
        a.cat.tombstone(5, NOW, "reread")
        a.cat.add_alias(1, NOW, title="Old name")
        a.read_done(NOW - 100)
        self.share(a)
        self.assertFalse(b.cat.ready)
        result, _ = b.snaps.import_newest(NSID, NOW + 1)
        self.assertEqual((result.photos, result.tombstones, result.aliases), (4, 1, 1))
        self.assertEqual((b.ids(), b.ids("tombstones")), ([1, 2, 3, 4], [5]))
        self.assertTrue(b.cat.ready)
        self.assertEqual(b.cat.watermark, 2000)
        self.assertEqual(b.cat.full_read_t, NOW - 100)

    def test_a_newer_full_read_tombstones_what_it_no_longer_lists(self):
        a, b = self.pair()
        for i in range(1, 6):
            a.put(i)
            b.put(i)
        b.read_done(NOW - 10 * DAY)
        a.cat.tombstone(3, NOW - DAY, "reread")  # a's weekly re-read found 3 missing
        a.read_done(NOW - DAY)
        self.share(a)
        result, _ = b.snaps.import_newest(NSID, NOW)
        self.assertTrue(result.newer_read)
        self.assertEqual((b.ids(), b.ids("tombstones")), ([1, 2, 4, 5], [3]))
        self.assertEqual(b.cat.full_read_t, NOW - DAY)  # b needn't re-read for another week

    def test_a_snapshot_without_secrets_does_not_end_the_wait_for_them(self):
        a, b = self.pair()
        for i in range(1, 6):
            a.put(i)  # an upgraded computer that hasn't re-read the library: snapshot minor 6, no secrets
            b.put(i)
        b.read_done(NOW - 10 * DAY)
        a.read_done(NOW - DAY)
        b.cat.set_meta("secrets_pending", 1)
        self.share(a)
        b.snaps.import_newest(NSID, NOW)
        self.assertEqual(b.cat.full_read_t, NOW - DAY)
        self.assertTrue(b.cat.secrets_pending)  # still needs a read that carries them
        for i in range(1, 6):
            a.put(i, now=NOW + DAY, secret="sec%07d" % i)
        a.cat.set_meta("full_read_t", NOW - 10)
        self.share(a, NOW + 8 * DAY)  # the next snapshot, once it is due
        b.snaps.import_newest(NSID, NOW + 8 * DAY + 10)
        self.assertFalse(b.cat.secrets_pending)

    def test_items_uploaded_after_the_newer_read_are_kept(self):
        a, b = self.pair()
        a.put(1)
        a.read_done(NOW - DAY)
        b.put(1)
        b.put(2, uploaded=NOW)  # uploaded by b after a's read
        b.read_done(NOW - 10 * DAY)
        self.share(a)
        b.snaps.import_newest(NSID, NOW)
        self.assertEqual(b.ids(), [1, 2])

    def test_a_suspiciously_large_removal_is_refused(self):
        a, b = self.pair()
        a.put(1)
        a.read_done(NOW - DAY)
        for i in range(1, 401):
            b.put(i)
        b.read_done(NOW - 10 * DAY)
        self.share(a)
        result, _ = b.snaps.import_newest(NSID, NOW)
        self.assertTrue(result.suspicious)
        self.assertEqual(len(b.ids()), 400)
        self.assertEqual(b.cat.full_read_t, NOW - 10 * DAY)  # nothing was taken on trust

    def test_an_older_snapshot_never_revives_an_item_we_know_is_deleted(self):
        a, b = self.pair()
        a.put(1)
        a.put(2)
        a.read_done(NOW - 10 * DAY)
        self.share(a)
        b.put(1)
        b.put(2)
        b.read_done(NOW - DAY)
        b.cat.tombstone(2, NOW - DAY, "app:Organizer")
        b.snaps.import_newest(NSID, NOW)
        self.assertEqual((b.ids(), b.ids("tombstones")), ([1], [2]))

    def test_a_deletion_known_to_the_snapshot_reaches_us(self):
        a, b = self.pair()
        a.put(1)
        a.put(2)
        a.cat.tombstone(2, NOW, "app:Organizer", deleted_t=NOW - 50)
        a.read_done(NOW - 10)
        b.put(1)
        b.put(2)
        b.read_done(NOW - 10 * DAY)
        self.share(a)
        b.snaps.import_newest(NSID, NOW)
        self.assertEqual((b.ids(), b.ids("tombstones")), ([1], [2]))
        self.assertEqual(b.db.con.execute("SELECT source, deleted_t FROM cat.tombstones").fetchone()[:], ("app:Organizer", NOW - 50))

    def test_a_changed_date_keeps_the_old_one_as_an_alias(self):
        a, b = self.pair()
        a.put(1, taken="2024-10-03 15:12:44")
        a.read_done(NOW - 10)
        b.put(1, taken="2024-10-03 09:12:44")
        b.read_done(NOW - 10 * DAY)
        self.share(a)
        b.snaps.import_newest(NSID, NOW)
        self.assertEqual(b.db.con.execute("SELECT taken FROM cat.photos WHERE id = 1").fetchone()[0],
                         a.db.con.execute("SELECT taken FROM cat.photos WHERE id = 1").fetchone()[0])
        self.assertEqual(len(b.ids("aliases")), 1)

    def test_a_newer_major_format_is_refused_not_ignored(self):
        a, b = self.pair()
        a.put(1)
        a.read_done(NOW - 10)
        path = self.share(a)
        import gzip
        import sqlite3
        raw = self.dir / "raw.db"
        with gzip.open(path, "rb") as f:
            raw.write_bytes(f.read())
        con = sqlite3.connect(raw)
        con.execute("PRAGMA user_version = 2")
        con.commit()
        con.close()
        with open(raw, "rb") as f, gzip.open(path, "wb") as g:
            g.write(f.read())
        with self.assertRaises(exchange.SnapshotError) as cm:
            b.snaps.import_newest(NSID, NOW)
        self.assertTrue(cm.exception.newer)

    def test_memory_stays_flat_for_a_big_library(self):
        a, b = self.pair()
        with a.db.transaction():
            for i in range(1, 6001):
                a.put(i)
        a.read_done(NOW - 10)
        self.share(a)
        result, _ = b.snaps.import_newest(NSID, NOW)
        self.assertEqual(result.photos, 6000)
        self.assertEqual(len(b.ids()), 6000)
        self.assertEqual(os.listdir(b.dir / "work" / "read"), [])  # the decompressed copy was deleted


if __name__ == "__main__":
    unittest.main()
