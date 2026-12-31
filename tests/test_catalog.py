"""flickrsync.catalog: reading the library in windows, refresh, tombstones, aliases, candidates."""
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401
from cedarwoodcommon import files
from flickrcommon import match
from flickrcommon.match import Local
from flickrsync import catalog as K
from flickrsync import db as D

HEX = "ab" * 20
taken = files.taken_to_seconds


class FakeLibrary:
    """Stands in for the Flickr client: answers people.getPhotos from a list, honouring upload windows
    and a paging cap (``cap`` pages per query, like a real limit)."""

    def __init__(self, items, per_page=500, cap=None):
        self.items = {i["id"]: i for i in items}
        self.per_page = per_page
        self.cap = cap
        self.calls = []

    def call(self, method, params=None, **kw):
        assert method == "flickr.people.getPhotos"
        self.calls.append(dict(params))
        lo = int(params.get("min_upload_date") or 0)
        hi = int(params.get("max_upload_date") or 10 ** 12)
        hits = sorted((i for i in self.items.values() if lo <= i["uploaded"] <= hi), key=lambda i: -i["uploaded"])
        pages = max(1, -(-len(hits) // self.per_page))
        page = int(params["page"])
        chunk = [] if (self.cap and page > self.cap) else hits[(page - 1) * self.per_page: page * self.per_page]
        return {"stat": "ok", "photos": {"pages": str(pages), "photo": [raw(i) for i in chunk]}}


def raw(i):
    return {"id": str(i["id"]), "title": i.get("title", ""), "datetaken": i.get("taken", "2020-01-02 03:04:05"),
            "datetakengranularity": str(i.get("gran", 0)), "dateupload": str(i["uploaded"]),
            "o_width": str(i.get("w", 4000)), "o_height": str(i.get("h", 3000)),
            "originalformat": i.get("fmt", "jpg"), "media": i.get("media", "photo"),
            "machine_tags": i.get("tags", ""), "server": "s", "originalsecret": "o"}


def item(n, uploaded=None, **kw):
    d = {"id": n, "uploaded": uploaded if uploaded is not None else 1_600_000_000 + n * 1000}
    d.update(kw)
    return d


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.db = D.Database(Path(self._tmp.name) / "data")
        self.addCleanup(self.db.close)
        self.cat = K.Catalog(self.db)
        self.now = 1_700_000_000

    def ids(self, table="photos"):
        return [r[0] for r in self.db.con.execute(f"SELECT id FROM cat.{table} ORDER BY id")]

    def put(self, fid, **kw):
        d = {"id": fid, "uploaded": 5, "taken": "2020-01-01 10:00:00"}
        d.update(kw)
        return self.cat.upsert(d, self.now)


class ParseTest(unittest.TestCase):
    def test_taken(self):
        self.assertEqual(K.parse_taken("1970-01-02 00:00:01"), 86401)
        self.assertIsNone(K.parse_taken("0000-00-00 00:00:00"))
        self.assertIsNone(K.parse_taken(""))

    def test_machine_tags(self):
        self.assertEqual(K.parse_machine_tags(f'trip flickrsync:sha1={HEX} flickrsync:by="my pc"'),
                         (bytes.fromhex(HEX), "my pc"))
        self.assertEqual(K.parse_machine_tags("flickrsync:sha1=nothex"), (None, None))
        self.assertEqual(K.parse_machine_tags(""), (None, None))


class ReadTest(Base):
    def test_first_read_makes_ready_and_sets_watermark(self):
        lib = FakeLibrary([item(n) for n in range(1, 6)])
        self.assertFalse(self.cat.ready)
        r = self.cat.read_all(lib, self.now)
        self.assertTrue(r.complete)
        self.assertEqual((r.items, r.new, r.tombstoned), (5, 5, 0))
        self.assertTrue(self.cat.ready)
        self.assertEqual(self.cat.watermark, 1_600_000_000 + 5000)
        self.assertEqual(self.cat.counts()["photos"], 5)

    def test_big_windows_are_split_so_everything_is_read(self):
        lib = FakeLibrary([item(n, uploaded=1_000_000 + n) for n in range(1, 61)], per_page=5, cap=K.MAX_PAGES)
        r = self.cat.read_all(lib, self.now)  # 60 items = 12 pages, more than the cap
        self.assertEqual(self.cat.counts()["photos"], 60)
        self.assertEqual(r.truncated, 0)

    def test_same_second_pileup_is_reported_not_hidden(self):
        lib = FakeLibrary([item(n, uploaded=1_000_000) for n in range(1, 61)], per_page=5, cap=K.MAX_PAGES)
        r = self.cat.read_all(lib, self.now)
        self.assertEqual(r.truncated, 1)
        self.assertEqual(self.cat.counts()["photos"], 40)

    def test_refresh_needs_first_read_and_fetches_only_new(self):
        lib = FakeLibrary([item(n) for n in range(1, 4)])
        with self.assertRaises(K.CatalogError):
            self.cat.refresh(lib, self.now)
        self.cat.read_all(lib, self.now)
        lib.items[99] = item(99, uploaded=self.now - 100)
        lib.calls.clear()
        r = self.cat.refresh(lib, self.now)
        self.assertEqual(r.new, 1)
        self.assertEqual(lib.calls[0]["min_upload_date"], 1_600_003_000 - K.OVERLAP)
        self.assertEqual(self.cat.watermark, self.now - 100)
        self.assertFalse(self.cat.refresh_due(self.now + 10))
        self.assertTrue(self.cat.refresh_due(self.now + K.REFRESH_INTERVAL))

    def test_stop_keeps_what_was_read_and_is_not_ready(self):
        lib = FakeLibrary([item(n, uploaded=1_000_000 + n) for n in range(1, 31)], per_page=5, cap=K.MAX_PAGES)
        with self.assertRaises(K.Stopped):
            self.cat.read_all(lib, self.now, stop=lambda: len(lib.calls) >= 2)
        self.assertFalse(self.cat.ready)
        self.assertGreater(self.cat.counts()["photos"], 0)

    def test_failed_read_tombstones_nothing(self):
        lib = FakeLibrary([item(n) for n in range(1, 4)])
        self.cat.read_all(lib, self.now)
        del lib.items[1]

        def boom():
            raise RuntimeError("network")
        with self.assertRaises(RuntimeError):
            self.cat.read_all(lib, self.now + 8 * 86400, gate=boom)
        self.assertEqual(self.cat.counts()["tombstones"], 0)

    def test_gate_is_called_before_each_call(self):
        lib = FakeLibrary([item(n) for n in range(1, 4)])
        gates = []
        self.cat.read_all(lib, self.now, gate=lambda: gates.append(1))
        self.assertEqual(len(gates), len(lib.calls))

    def test_full_read_due_weekly(self):
        lib = FakeLibrary([item(1)])
        self.cat.read_all(lib, self.now)
        self.assertFalse(self.cat.full_read_due(self.now + 6 * 86400))
        self.assertTrue(self.cat.full_read_due(self.now + 7 * 86400))


class TombstoneTest(Base):
    def setUp(self):
        super().setUp()
        self.lib = FakeLibrary([item(n, title=f"IMG_{n}") for n in range(1, 6)])
        self.cat.read_all(self.lib, self.now)
        self.later = self.now + 8 * 86400

    def test_reread_tombstones_items_gone_from_flickr(self):
        del self.lib.items[2]
        r = self.cat.read_all(self.lib, self.later)
        self.assertEqual(r.tombstoned, 1)
        self.assertEqual(self.ids("tombstones"), [2])
        self.assertNotIn(2, self.ids())
        self.assertEqual(self.db.con.execute("SELECT source, title FROM cat.tombstones").fetchone(),
                         ("reread", "IMG_2"))
        self.assertEqual(self.cat.full_read_t, self.later)

    def test_recent_uploads_not_listed_yet_are_not_tombstoned(self):
        self.put(50, uploaded=self.later - 60, title="new")
        r = self.cat.read_all(self.lib, self.later)
        self.assertEqual(r.tombstoned, 0)
        self.assertIn(50, self.ids())

    def test_a_suspicious_reread_changes_nothing(self):
        lib = FakeLibrary([item(n) for n in range(1, 301)])
        self.cat.read_all(lib, self.now)
        before = self.cat.full_read_t
        for n in range(1, 201):
            del lib.items[n]
        r = self.cat.read_all(lib, self.later)
        self.assertTrue(r.suspicious)
        self.assertEqual(r.tombstoned, 0)
        self.assertEqual(self.cat.full_read_t, before)
        self.assertEqual(self.cat.counts()["tombstones"], 0)

    def test_a_tombstoned_item_that_is_listed_again_comes_back(self):
        self.assertTrue(self.cat.tombstone(3, self.now, "app:organizer"))
        self.assertEqual(self.ids("tombstones"), [3])
        self.cat.read_all(self.lib, self.later)  # Flickr still lists it
        self.assertEqual(self.ids("tombstones"), [])
        self.assertIn(3, self.ids())

    def test_tombstone_unknown_item_does_nothing(self):
        self.assertFalse(self.cat.tombstone(777, self.now, "app:x"))
        self.assertEqual(self.ids("tombstones"), [])

    def test_tombstone_keeps_size_and_time(self):
        self.cat.tombstone(4, self.now, "app:x", size=1234, deleted_t=self.now - 5)
        self.assertEqual(self.db.con.execute("SELECT size, deleted_t, source FROM cat.tombstones").fetchone(),
                         (1234, self.now - 5, "app:x"))


class AliasTest(Base):
    def test_changed_date_and_title_keep_first_values(self):
        self.put(1, title="IMG_1")
        self.assertEqual(self.put(1, taken="2021-06-06 10:00:00", title="Holiday"), "changed")
        self.assertEqual(self.put(1, taken="2021-06-06 10:00:00", title="Holiday"), "same")
        rows = self.db.con.execute("SELECT taken, title FROM cat.aliases WHERE id = 1").fetchall()
        self.assertEqual(rows, [(taken("2020-01-01 10:00:00"), "IMG_1")])

    def test_aliases_are_capped(self):
        self.put(1, title="a")
        for n in range(10):
            self.put(1, taken=f"2021-01-0{n % 9 + 1} 10:00:00", title=f"t{n}")
        self.assertLessEqual(self.cat.counts()["aliases"], K.MAX_ALIASES)

    def test_removed_fingerprint_tag_is_remembered(self):
        self.put(1, machine_tags=f"flickrsync:sha1={HEX}")
        self.put(1, machine_tags="")
        self.assertEqual(self.db.con.execute("SELECT sha1 FROM cat.photos").fetchone()[0], bytes.fromhex(HEX))

    def test_unknown_taken_does_not_alias(self):
        self.put(1)
        self.put(1, taken="0000-00-00 00:00:00")
        self.assertEqual(self.cat.counts()["aliases"], 0)


class CandidateTest(Base):
    def setUp(self):
        super().setUp()
        self.t = taken("2020-05-05 12:00:00")
        self.put(1, taken="2020-05-05 12:00:00", title="IMG_0001", width=4000, height=3000, format="jpg",
                 machine_tags=f"flickrsync:sha1={HEX}")
        self.put(2, taken="2020-05-06 12:00:00", title="Clip", media="video", width=1920, height=1080, format="mov")
        self.put(3, taken="2019-01-01 00:00:00", title="other")
        self.put(4, taken="2018-01-01 00:00:00", title="gone", width=10, height=10, format="jpg")
        self.cat.tombstone(4, self.now, "app:x", size=99)

    def ids(self, cands):
        return sorted(c.id for c in cands)

    def test_a_lookup_says_when_it_left_items_out(self):
        local = Local("photo", "IMG_0001.jpg", "jpg")
        self.put(5, title="IMG_0001")
        self.assertFalse(self.cat.find_candidates(local, limit=2).cut)
        self.put(6, title="IMG_0001")
        found = self.cat.find_candidates(local, limit=2)
        self.assertTrue(found.cut)
        self.assertEqual(len(found), 2)

    def test_each_kind_of_hit_has_its_own_cap(self):
        self.put(5, title="pair")
        self.put(6, title="pair")
        self.put(7, taken="2021-03-03 03:03:03", title="other name")
        local = Local("photo", "pair.jpg", "jpg", taken=taken("2021-03-03 03:03:03"))
        found = self.cat.find_candidates(local, limit=2)
        self.assertEqual((self.ids(found), found.cut), ([5, 6, 7], False))

    def test_a_kind_is_cut_when_its_queries_add_up(self):
        for i in (5, 6):  # the whole file name
            self.put(i, title="pair.jpg")
        self.put(7, title="pair")  # and the name without its extension
        self.assertTrue(self.cat.find_candidates(Local("photo", "pair.jpg", "jpg"), limit=2).cut)

    def test_the_item_with_name_and_date_is_kept_when_both_crowds_are_cut(self):
        for i in (5, 6, 7):  # same name
            self.put(i, title="pair")
        for i in (8, 9, 10):  # same date
            self.put(i, taken="2021-03-03 03:03:03", title=f"P{i}")
        self.put(900, taken="2021-03-03 03:03:03", title="pair")
        local = Local("photo", "pair.jpg", "jpg", taken=taken("2021-03-03 03:03:03"))
        found = self.cat.find_candidates(local, limit=2)
        self.assertIn(900, self.ids(found))
        self.assertTrue(found.cut)

    def test_a_lookup_cut_inside_one_query_of_repeated_earlier_names(self):
        self.put(5, title="now")
        for t in (1, 2, 3):
            self.db.con.execute("INSERT INTO cat.aliases (id, taken, title, seen_t) VALUES (5, NULL, 'before', ?)", (t,))
        self.assertTrue(self.cat.find_candidates(Local("photo", "before", "jpg"), limit=2).cut)

    def test_by_date_name_and_fingerprint(self):
        self.assertEqual(self.ids(self.cat.find_candidates(Local("photo", "x.jpg", "jpg", taken=self.t))), [1])
        self.assertEqual(self.ids(self.cat.find_candidates(Local("photo", "img_0001.JPG", "jpg"))), [1])
        self.assertEqual(self.ids(self.cat.find_candidates(
            Local("photo", "zzz.jpg", "jpg", sha1=bytes.fromhex(HEX)))), [1])
        self.assertEqual(self.cat.find_candidates(Local("photo", "nothing.jpg", "jpg", taken=5)), [])

    def test_candidate_fields(self):
        (c,) = self.cat.find_candidates(Local("photo", "IMG_0001.jpg", "jpg", taken=self.t))
        self.assertEqual((c.media, c.taken, c.taken_gran, c.width, c.height, c.format, c.title, c.deleted),
                         ("photo", self.t, 0, 4000, 3000, "jpg", "IMG_0001", False))
        self.assertEqual(c.sha1, bytes.fromhex(HEX))

    def test_video_date_window(self):
        near = self.cat.find_candidates(Local("video", "other.mov", "mov", taken=taken("2020-05-06 20:00:00")))
        self.assertIn(2, self.ids(near))
        far = self.cat.find_candidates(Local("video", "other.mov", "mov", taken=taken("2020-05-09 12:00:00")))
        self.assertNotIn(2, self.ids(far))

    def test_a_busy_day_cannot_push_out_the_matching_video(self):
        for i in range(100, 160):  # 60 photos in the video's +/-26 hour window, all with lower IDs
            self.put(i, taken="2020-05-06 12:30:00", title=f"P{i}", width=10, height=10, format="jpg")
        self.put(200, taken="2020-05-06 12:00:00", title="Clip2", media="video", width=1920, height=1080,
                 format="mov")
        got = self.cat.find_candidates(Local("video", "other.mov", "mov", taken=taken("2020-05-06 12:00:00")))
        self.assertEqual(self.ids(got), [2, 3, 200])  # videos, and item 3 by its name; none of the 60 photos

    def test_a_fingerprint_hit_survives_the_cap(self):
        for i in range(100, 160):  # many items from the same second, with lower IDs than the real match
            self.put(i, taken="2020-05-07 12:00:00", title=f"P{i}", width=10, height=10, format="jpg")
        other = "ab" * 20
        self.put(900, taken="2020-05-07 12:00:00", title="Real", width=10, height=10, format="jpg",
                 machine_tags=f"flickrsync:sha1={other}")
        got = self.cat.find_candidates(Local("photo", "x.jpg", "jpg", taken=taken("2020-05-07 12:00:00"),
                                             sha1=bytes.fromhex(other)), limit=40)
        self.assertEqual(len(got), 42)  # 40 from that second, and two with the fingerprint
        self.assertIn(900, self.ids(got))

    def test_tombstones_are_candidates_with_size(self):
        (c,) = self.cat.find_candidates(Local("photo", "gone.jpg", "jpg"))
        self.assertEqual((c.id, c.deleted, c.size), (4, True, 99))

    def test_aliases_find_edited_items(self):
        self.put(3, taken="2022-02-02 02:02:02", title="Renamed")
        old = taken("2019-01-01 00:00:00")
        got = self.cat.find_candidates(Local("photo", "other.jpg", "jpg", taken=old))
        self.assertEqual(self.ids(got), [3])
        self.assertEqual(got[0].alias_titles, ("other",))
        self.assertEqual(got[0].alias_taken, (old,))

    def test_a_deleted_item_is_still_found_by_its_earlier_date_and_title(self):
        self.put(3, taken="2022-02-02 02:02:02", title="Renamed")  # edited: the old values become aliases
        self.cat.tombstone(3, self.now, "app:x")  # then deleted
        old = taken("2019-01-01 00:00:00")
        by_date = self.cat.find_candidates(Local("photo", "zzz.jpg", "jpg", taken=old))
        self.assertEqual([(c.id, c.deleted) for c in by_date], [(3, True)])
        self.assertEqual((by_date[0].alias_taken, by_date[0].alias_titles), ((old,), ("other",)))
        by_name = self.cat.find_candidates(Local("photo", "other.jpg", "jpg"))
        self.assertEqual([(c.id, c.deleted) for c in by_name], [(3, True)])

    def test_an_alias_is_reported_only_under_the_table_its_item_is_in(self):
        self.put(3, taken="2022-02-02 02:02:02", title="Renamed")
        old = taken("2019-01-01 00:00:00")
        live = self.cat.find_candidates(Local("photo", "zzz.jpg", "jpg", taken=old))
        self.assertEqual([(c.id, c.deleted) for c in live], [(3, False)])
        self.cat.tombstone(3, self.now, "app:x")
        gone = self.cat.find_candidates(Local("photo", "zzz.jpg", "jpg", taken=old))
        self.assertEqual([(c.id, c.deleted) for c in gone], [(3, True)])  # once, not in both

    def test_works_with_the_matcher(self):
        loc = Local("photo", "IMG_0001.JPG", "jpg", 3000, 4000, taken=self.t)
        self.assertEqual(match.match(loc, self.cat.find_candidates(loc)).how, match.STRONG)
        gone = Local("photo", "gone.jpg", "jpg", 10, 10, taken=taken("2018-01-01 00:00:00"))
        r = match.match(gone, self.cat.find_candidates(gone))
        self.assertEqual((r.how, r.deleted), (match.STRONG, True))
        edited = Local("photo", "other.jpg", "jpg", 4000, 3000, taken=taken("2019-01-01 00:00:00"))
        self.put(3, taken="2022-02-02 02:02:02", title="Renamed", width=4000, height=3000, format="jpg")
        self.assertEqual(match.match(edited, self.cat.find_candidates(edited)).how, match.STRONG)

    def test_candidates_are_capped(self):
        for n in range(100, 160):
            self.put(n, taken="2020-05-05 12:00:00", title=f"b{n}")
        got = self.cat.find_candidates(Local("photo", "x.jpg", "jpg", taken=self.t), limit=10)
        self.assertEqual(len(got), 10)


if __name__ == "__main__":
    unittest.main()
