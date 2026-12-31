"""Step 9c-1: the Review tab (flickrsync/review.py and its routes), through real services and real HTTP."""
import hashlib
import http.client
import json
import os
import unittest
from unittest import mock

import support  # noqa: F401  (makes the repository importable)

from test_services import NOW, NSID
from test_views import Data

from flickrsync import heic, review, views
from flickrsync.db import DECISION, FORMAT, KIND, MODE, REASON, STATUS, WHY, pack_ids


def jpeg_bytes(width=80, height=60):
    """A real JPEG, so the preview code runs for real (Pillow is installed here; the test is skipped without it)."""
    from PIL import Image
    import io
    out = io.BytesIO()
    Image.new("RGB", (width, height), (200, 30, 30)).save(out, format="JPEG")
    return out.getvalue()


class Reviewing(Data):
    """A folder on disk with files waiting in Review, and library items they might be."""

    def setUp(self):
        super().setUp()
        self.root = self.tmp / "pics"
        self.root.mkdir()
        self.folder_id = self.folder(str(self.root), MODE.WATCHED, scan_t=NOW)

    def add_photo(self, fid, *, secret="abcdef0123", server="srv", title="IMG", taken=1_500_000_000, w=4000, h=3000,
                  uploaded=1_600_000_000):
        self.con.execute("INSERT INTO cat.photos (id, media, taken, taken_gran, uploaded, width, height, format, title, "
                         "server, osecret, secret) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                         (fid, 0, taken, 0, uploaded, w, h, "jpg", title, server, "o", secret))

    def add_tombstone(self, fid):
        self.con.execute("INSERT INTO cat.tombstones (id, deleted_t, source, media, taken, width, height, format, title, size) "
                         "VALUES (?,?,?,?,?,?,?,?,?,?)", (fid, NOW, "reread", 0, 1, 2, 3, "jpg", "gone", 1234))

    def review_file(self, name, cands, *, why=WHY.UNCONFIRMED, data=None, kind=KIND.photo, sha1=None, sub=""):
        """A file on disk (so it can be read) waiting in Review with these candidate IDs."""
        folder = self.root / sub if sub else self.root
        folder.mkdir(exist_ok=True)
        path = folder / name
        path.write_bytes(data if data is not None else b"x" * 100)
        st = path.stat()
        dir_id = self.con.execute("SELECT id FROM dirs WHERE folder_id = ? AND path = ?", (self.folder_id, sub)).fetchone()
        dir_id = dir_id[0] if dir_id else self.con.execute("INSERT INTO dirs (folder_id, path) VALUES (?,?)",
                                                          (self.folder_id, sub)).lastrowid
        fid = self.con.execute(
            "INSERT INTO files (dir_id, name, size, mtime, kind, fmt, taken, width, height, sha1, status, status_t) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (dir_id, name, st.st_size, int(st.st_mtime), kind, FORMAT.jpg, 1_500_000_000, 4000, 3000, sha1,
             STATUS.REVIEW, NOW)).lastrowid
        self.con.execute("INSERT INTO review (file_id, t, why, cands) VALUES (?,?,?,?)", (fid, NOW + fid, why, pack_ids(cands)))
        return fid


class TestPage(Reviewing):
    def test_counts_and_candidates_with_previews(self):
        self.add_photo(101)
        self.add_photo(102, secret=None)  # not read again yet: no preview address
        self.add_tombstone(103)
        a = self.review_file("a.jpg", [101])
        self.review_file("b.jpg", [101, 102, 103], why=WHY.SEVERAL)
        self.review_file("c.mov", [103], why=WHY.TOMBSTONE, kind=KIND.video)
        d = review.page(self.svc)
        self.assertEqual(d["counts"], {"all": 3, "photo": 2, "video": 1})
        self.assertEqual([r["name"] for r in d["rows"]], ["a.jpg", "b.jpg", "c.mov"])
        first = d["rows"][0]
        self.assertEqual((first["id"], first["media"], first["can_same"]), (a, "photo", True))
        c = first["candidates"][0]
        self.assertEqual(c["thumb"], "https://live.staticflickr.com/srv/101_abcdef0123_q.jpg")
        self.assertEqual((c["title"], c["width"], c["height"], c["deleted"]), ("IMG", 4000, 3000, False))
        self.assertEqual(c["url"], f"https://www.flickr.com/photos/{NSID}/101")
        several = d["rows"][1]
        self.assertFalse(several["can_same"])
        self.assertEqual([x["thumb"] is not None for x in several["candidates"]], [True, False, False])
        self.assertTrue(several["candidates"][2]["deleted"])
        self.assertEqual(several["candidates"][2]["size"], 1234)
        self.assertEqual(several["reason"], "2 photos on Flickr and 1 deleted from it could be this one.")
        self.assertEqual(d["rows"][2]["media"], "video")
        self.assertEqual(d["rows"][2]["reason"], "1 video deleted from Flickr could be this one.")

    def test_each_candidate_says_what_is_the_same_and_what_differs(self):
        self.add_photo(101, title="a", taken=1_400_000_000)
        self.add_photo(102, title="other", taken=1_600_000_000, w=3000, h=4000)
        self.review_file("a.jpg", [101, 102])
        first, second = review.page(self.svc)["rows"][0]["candidates"]
        self.assertEqual((first["same"], first["diff"], first["note"]),
                         ("file name, pixel size", "date taken", ""))
        self.assertEqual((second["same"], second["diff"], second["note"]),
                         ("pixel size", "file name, date taken",
                          "Flickr's date is just its upload time."))

    def test_a_file_with_no_date_says_so_by_name(self):
        self.add_photo(101, title="a")
        fid = self.review_file("a.jpg", [101])
        self.con.execute("UPDATE files SET taken = NULL WHERE id = ?", (fid,))
        c = review.page(self.svc)["rows"][0]["candidates"][0]
        self.assertEqual(c["note"], "a has no date taken.")

    def test_filters_and_paging(self):
        self.add_photo(101)
        for i in range(review.PAGE_SIZE + 3):
            self.review_file(f"p{i:02d}.jpg", [101])
        self.review_file("v.mov", [101], kind=KIND.video)
        self.assertEqual(len(review.page(self.svc)["rows"]), review.PAGE_SIZE)
        self.assertEqual(len(review.page(self.svc, page=2)["rows"]), 4)
        self.assertEqual([r["name"] for r in review.page(self.svc, kind="video")["rows"]], ["v.mov"])
        self.assertEqual(review.page(self.svc, kind="photo")["total"], review.PAGE_SIZE + 3)
        self.assertEqual(review.page(self.svc, page=999_999)["rows"], [])

    def test_only_files_in_review_are_listed(self):
        self.add_photo(101)
        fid = self.review_file("a.jpg", [101])
        self.con.execute("UPDATE files SET status = ? WHERE id = ?", (STATUS.SKIPPED, fid))  # e.g. the "skip" setting
        self.assertEqual(review.page(self.svc)["counts"]["all"], 0)


@unittest.skipUnless(heic.available(), "Pillow isn't installed here")
class TestPreview(Reviewing):
    def test_a_jpeg_gets_a_small_jpeg_and_is_remembered(self):
        fid = self.review_file("a.jpg", [], data=jpeg_bytes(800, 600))
        body, ctype = review.preview(self.svc, fid)
        self.assertEqual(ctype, "image/jpeg")
        self.assertTrue(body.startswith(b"\xff\xd8"))
        self.assertLess(len(body), 20_000)
        with mock.patch.object(heic, "thumbnail_jpeg", side_effect=AssertionError("decoded again")):
            self.assertEqual(review.preview(self.svc, fid)[0], body)  # from memory

    def test_without_pillow_a_small_picture_is_sent_as_it_is(self):
        data = jpeg_bytes()
        fid = self.review_file("a.jpg", [], data=data)
        with mock.patch.object(heic, "thumbnail_jpeg", side_effect=heic.HeicUnavailable("no")):
            self.assertEqual(review.preview(self.svc, fid), (data, "image/jpeg"))
            self.assertIsNone(review.thumbs(self.svc).get((fid, len(data), int(os.stat(self.root / "a.jpg").st_mtime))))
            self.con.execute("UPDATE files SET size = ? WHERE id = ?", (review.RAW_PREVIEW_MAX + 1, fid))
            os.utime(self.root / "a.jpg", None)
            self.assertIsNone(review.preview(self.svc, fid))  # too big to send whole

    def test_nothing_for_videos_missing_changed_or_decided_files(self):
        video = self.review_file("v.mov", [], kind=KIND.video)
        self.assertIsNone(review.preview(self.svc, video))
        fid = self.review_file("a.jpg", [], data=jpeg_bytes())
        self.assertIsNotNone(review.preview(self.svc, fid))
        (self.root / "a.jpg").write_bytes(jpeg_bytes(90, 70) + b"more")  # changed since it was indexed
        self.assertIsNone(review.preview(self.svc, fid))
        gone = self.review_file("b.jpg", [], data=jpeg_bytes())
        (self.root / "b.jpg").unlink()
        self.assertIsNone(review.preview(self.svc, gone))
        done = self.review_file("c.jpg", [], data=jpeg_bytes())
        self.con.execute("UPDATE files SET status = ? WHERE id = ?", (STATUS.QUEUED, done))
        self.assertIsNone(review.preview(self.svc, done))  # only files in Review are served
        self.assertIsNone(review.preview(self.svc, 999_999))

    def test_any_error_from_the_decoder_means_no_preview(self):
        fid = self.review_file("a.jpg", [], data=jpeg_bytes())
        for exc in (ValueError("bad"), MemoryError(), RuntimeError("x")):
            with mock.patch.object(heic, "thumbnail_jpeg", side_effect=exc):
                self.assertIsNone(review.preview(self.svc, fid))

    def test_the_cache_has_a_fixed_size(self):
        cache = review.Thumbs(limit=3)
        for i in range(10):
            cache.put((i,), (b"x", "image/jpeg"))
        self.assertIsNone(cache.get((0,)))
        self.assertIsNotNone(cache.get((9,)))
        self.assertEqual(len(cache._items), 3)


class TestDeciding(Reviewing):
    def test_same_is_recorded_for_every_computer_and_applied_here(self):
        self.add_photo(101)
        fid = self.review_file("a.jpg", [101], data=b"abc")
        status, body = review.decide(self.svc, fid, same=True, flickr_id=101)
        self.assertEqual((status, body), (200, {"ok": True}))
        row = self.con.execute("SELECT status, reason, flickr_id, sha1 FROM files WHERE id = ?", (fid,)).fetchone()
        self.assertEqual(row[:3], (STATUS.SKIPPED, REASON.MARKED_SAME, 101))
        self.assertEqual(row[3], hashlib.sha1(b"abc").digest())  # read now: nothing had fingerprinted it yet
        self.assertEqual(self.svc.decisions.lookup(hashlib.sha1(b"abc").digest()), (DECISION.SAME, 101))
        self.assertTrue(list((self.svc.shared / "decisions").glob("*.jsonl")))  # the other computers will see it
        self.assertEqual(review.counts(self.svc)["all"], 0)

    def test_upload_anyway_queues_the_file_and_is_recorded(self):
        self.add_photo(101)
        fid = self.review_file("a.jpg", [101], data=b"abc", sha1=hashlib.sha1(b"abc").digest())
        self.assertEqual(review.decide(self.svc, fid, same=False)[0], 200)
        self.assertEqual(self.con.execute("SELECT status FROM files WHERE id = ?", (fid,)).fetchone()[0], STATUS.QUEUED)
        self.assertEqual(self.svc.decisions.lookup(hashlib.sha1(b"abc").digest())[0], DECISION.UPLOAD)

    def test_same_needs_one_of_the_candidates_shown(self):
        self.add_photo(101)
        fid = self.review_file("a.jpg", [101])
        for bad in (None, 999):
            self.assertEqual(review.decide(self.svc, fid, same=True, flickr_id=bad)[0], 400)
        self.assertEqual(self.con.execute("SELECT status FROM files WHERE id = ?", (fid,)).fetchone()[0], STATUS.REVIEW)

    def test_a_file_that_is_not_waiting_cannot_be_decided(self):
        self.add_photo(101)
        fid = self.review_file("a.jpg", [101])
        self.assertEqual(review.decide(self.svc, fid, same=False)[0], 200)
        self.assertEqual(review.decide(self.svc, fid, same=False)[0], 409)  # a second click, or another computer got there
        self.assertEqual(review.decide(self.svc, 999_999, same=False)[0], 409)

    def test_a_file_that_cannot_be_read_is_not_decided(self):
        self.add_photo(101)
        fid = self.review_file("a.jpg", [101])
        (self.root / "a.jpg").unlink()
        status, body = review.decide(self.svc, fid, same=False)
        self.assertEqual(status, 409)
        self.assertIn("read", body["error"])
        self.assertEqual(self.con.execute("SELECT status FROM files WHERE id = ?", (fid,)).fetchone()[0], STATUS.REVIEW)

    def test_an_unwritable_shared_folder_changes_nothing(self):
        self.add_photo(101)
        fid = self.review_file("a.jpg", [101])
        with mock.patch.object(self.svc.decisions, "record", side_effect=OSError("locked")):
            status, body = review.decide(self.svc, fid, same=False)
        self.assertEqual(status, 503)
        self.assertEqual(self.con.execute("SELECT status FROM files WHERE id = ?", (fid,)).fetchone()[0], STATUS.REVIEW)

    def test_same_cannot_name_a_photo_that_was_deleted_from_flickr(self):
        self.add_tombstone(103)
        fid = self.review_file("a.jpg", [103], why=WHY.TOMBSTONE)
        self.assertEqual(review.decide(self.svc, fid, same=True, flickr_id=103)[0], 400)
        self.assertEqual(self.con.execute("SELECT status FROM files WHERE id = ?", (fid,)).fetchone()[0], STATUS.REVIEW)

    def test_a_file_settled_while_it_was_being_read_is_not_shared(self):
        self.add_photo(101)
        fid = self.review_file("a.jpg", [101], data=b"abc")  # no fingerprint yet: reading it takes a moment
        real = review._fingerprint

        def settled_meanwhile(*a, **k):
            out = real(*a, **k)
            self.svc.matcher.decide_upload(fid, NOW)  # another click or thread gets there first
            return out
        with mock.patch.object(review, "_fingerprint", settled_meanwhile),                 mock.patch.object(self.svc.decisions, "record") as record:
            status, _body = review.decide(self.svc, fid, same=False)
        self.assertEqual(status, 409)
        record.assert_not_called()  # the other computers were told nothing

    def test_bulk_same_only_takes_files_with_a_single_live_candidate(self):
        self.add_photo(101)
        self.add_photo(102)
        self.add_tombstone(103)
        one = self.review_file("one.jpg", [101], data=b"1")
        self.review_file("two.jpg", [101, 102], why=WHY.SEVERAL, data=b"2")
        self.review_file("gone.jpg", [103], why=WHY.TOMBSTONE, data=b"3")
        out = review.bulk(self.svc, same=True)
        self.assertEqual((out["done"], out["left_for_you"], out["failed"]), (1, 2, 0))
        self.assertEqual(self.con.execute("SELECT status FROM files WHERE id = ?", (one,)).fetchone()[0], STATUS.SKIPPED)
        self.assertEqual(review.counts(self.svc)["all"], 2)

    def test_a_lookup_that_left_items_out_says_so_and_is_left_out_of_same_for_all(self):
        self.add_photo(101)
        self.review_file("cut.jpg", [101], why=WHY.TOO_MANY, data=b"4")
        self.review_file("clip.mov", [101], why=WHY.TOO_MANY, kind=KIND.video, data=b"5")
        self.assertEqual([x["reason"] for x in review.page(self.svc)["rows"]],
                         [f"Too many {n} on Flickr share this name or date to check them all." for n in ("photos", "videos")])
        out = review.bulk(self.svc, same=True)
        self.assertEqual((out["done"], out["left_for_you"]), (0, 2))

    def test_bulk_upload_takes_every_file_of_the_kind_asked_for(self):
        self.add_photo(101)
        self.review_file("a.jpg", [101], data=b"1")
        self.review_file("b.jpg", [101], data=b"2")
        video = self.review_file("v.mov", [101], data=b"3", kind=KIND.video)
        out = review.bulk(self.svc, same=False, kind="photo")
        self.assertEqual((out["done"], out["failed"]), (2, 0))
        self.assertEqual(self.con.execute("SELECT status FROM files WHERE id = ?", (video,)).fetchone()[0], STATUS.REVIEW)
        self.assertEqual(review.bulk(self.svc, same=False)["done"], 1)

    def test_bulk_stops_when_the_shared_folder_cannot_be_written(self):
        self.add_photo(101)
        for n in "abc":
            self.review_file(f"{n}.jpg", [101], data=n.encode())
        with mock.patch.object(self.svc.decisions, "record", side_effect=OSError("locked")):
            out = review.bulk(self.svc, same=False)
        self.assertEqual((out["done"], out["failed"], out["left"]), (0, 1, 2))


class TestSkippedUpload(Reviewing):
    """**Upload again** and **Upload anyway** on the Skipped tab (decision #194)."""

    def skipped(self, name, reason, *, flickr_id=None, data=b"abc"):
        fid = self.review_file(name, [101], data=data)
        self.con.execute("DELETE FROM review WHERE file_id = ?", (fid,))
        self.con.execute("UPDATE files SET status = ?, reason = ?, flickr_id = ? WHERE id = ?",
                         (STATUS.SKIPPED, reason, flickr_id, fid))
        return fid

    def status_of(self, fid):
        return self.con.execute("SELECT status FROM files WHERE id = ?", (fid,)).fetchone()[0]

    def test_upload_again_names_the_deleted_item_for_the_other_apps(self):
        fid = self.skipped("gone.jpg", REASON.DELETED, flickr_id=103)
        self.assertEqual(review.upload_skipped(self.svc, fid), (200, {"ok": True}))
        self.assertEqual(self.status_of(fid), STATUS.QUEUED)
        self.assertEqual(self.svc.decisions.lookup(hashlib.sha1(b"abc").digest()), (DECISION.UPLOAD_AGAIN, 103))

    def test_upload_anyway_on_a_possible_match(self):
        fid = self.skipped("maybe.jpg", REASON.POSSIBLE_MATCH, flickr_id=101)
        self.assertEqual(review.upload_skipped(self.svc, fid)[0], 200)
        self.assertEqual(self.status_of(fid), STATUS.QUEUED)
        self.assertEqual(self.svc.decisions.lookup(hashlib.sha1(b"abc").digest())[0], DECISION.UPLOAD)

    def test_a_file_already_in_the_library_is_not_queued(self):
        fid = self.skipped("maybe.jpg", REASON.POSSIBLE_MATCH, flickr_id=101)
        self.add_photo(555)
        self.con.execute("UPDATE cat.photos SET sha1 = ? WHERE id = 555", (hashlib.sha1(b"abc").digest(),))
        status, body = review.upload_skipped(self.svc, fid)
        self.assertEqual(status, 200)
        self.assertIn("already on Flickr", body["message"])
        self.assertEqual(self.con.execute("SELECT status, reason, flickr_id FROM files WHERE id = ?", (fid,)).fetchone(),
                         (STATUS.SKIPPED, REASON.ON_FLICKR, 555))
        self.assertIsNone(self.svc.decisions.lookup(hashlib.sha1(b"abc").digest()))

    def test_a_gone_file_keeps_its_entry_even_with_a_fingerprint(self):
        fid = self.skipped("gone.jpg", REASON.DELETED, flickr_id=103)
        self.con.execute("UPDATE files SET sha1 = ? WHERE id = ?", (hashlib.sha1(b"abc").digest(), fid))
        (self.root / "gone.jpg").unlink()
        self.assertEqual(review.upload_skipped(self.svc, fid)[0], 409)
        self.assertEqual(self.status_of(fid), STATUS.SKIPPED)

    def test_the_type_and_size_settings_still_apply(self):
        fid = self.skipped("big.jpg", REASON.POSSIBLE_MATCH, data=b"x" * ((1 << 20) + 1))
        for name, value, said in (("upload_photos", False, "turned off"), ("max_photo_mb", 1, "size limit")):
            was = self.svc.settings.get(name)
            self.svc.settings.set(name, value, NOW)
            status, body = review.upload_skipped(self.svc, fid)
            self.assertEqual((status, self.status_of(fid)), (409, STATUS.SKIPPED), name)
            self.assertIn(said, body["error"])
            self.svc.settings.set(name, was, NOW)
        self.assertEqual(review.upload_skipped(self.svc, fid)[0], 200)

    def test_a_paired_app_can_only_send_a_deleted_file(self):
        fid = self.skipped("maybe.jpg", REASON.POSSIBLE_MATCH, flickr_id=101)
        self.assertEqual(review.upload_skipped(self.svc, fid, only=REASON.DELETED)[0], 409)
        self.assertEqual(self.status_of(fid), STATUS.SKIPPED)

    def test_no_other_file_can_be_sent_from_the_skip_log(self):
        others = [r for r, _name in REASON.labels.items() if r not in (REASON.DELETED, REASON.POSSIBLE_MATCH)]
        for i, reason in enumerate(others):
            fid = self.skipped(f"f{i}.jpg", reason, flickr_id=101)
            self.assertEqual(review.upload_skipped(self.svc, fid)[0], 409, reason)
            self.assertEqual(self.status_of(fid), STATUS.SKIPPED)
        waiting = self.review_file("w.jpg", [101])
        self.assertEqual(review.upload_skipped(self.svc, waiting)[0], 409)  # Review has its own buttons
        self.assertEqual(review.upload_skipped(self.svc, 999_999)[0], 409)
        self.assertIsNone(self.svc.decisions.lookup(hashlib.sha1(b"abc").digest()))  # nothing was shared

    def test_a_file_that_cannot_be_read_or_shared_stays_skipped(self):
        fid = self.skipped("gone.jpg", REASON.DELETED, flickr_id=103)
        with mock.patch.object(self.svc.decisions, "record", side_effect=OSError("gone")):
            self.assertEqual(review.upload_skipped(self.svc, fid)[0], 503)
        self.con.execute("UPDATE files SET sha1 = NULL WHERE id = ?", (fid,))
        (self.root / "gone.jpg").unlink()
        self.assertEqual(review.upload_skipped(self.svc, fid)[0], 409)
        self.assertEqual(self.status_of(fid), STATUS.SKIPPED)


class TestRoutes(Reviewing):
    def setUp(self):
        super().setUp()
        self.svc.close()
        self.svc = self.build(serve=True, dashboard_ports=[0])
        self.svc.start()
        self.port = self.svc.dashboard.port
        self.con = self.svc.db.con

    def call(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            h = {"Host": f"127.0.0.1:{self.port}"}
            data = None
            if method == "POST":
                h.update({"X-FlickrSync-Dashboard": "1", "Content-Type": "application/json"})
                data = json.dumps(body or {})
            c.request(method, path, body=data, headers=h)
            r = c.getresponse()
            return r.status, dict(r.getheaders()), r.read()
        finally:
            c.close()

    def test_the_list_and_the_decisions_over_http(self):
        self.add_photo(101)
        a = self.review_file("a.jpg", [101], data=b"a")
        b = self.review_file("b.jpg", [101], data=b"b")
        status, _h, raw = self.call("GET", "/api/review?kind=photo&page=1")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["counts"]["all"], 2)
        self.assertEqual(self.call("POST", "/api/review/same", {"id": a, "flickr_id": 101})[0], 200)
        self.assertEqual(self.call("POST", "/api/review/upload", {"id": b})[0], 200)
        self.assertEqual(json.loads(self.call("GET", "/api/review")[2])["counts"]["all"], 0)

    def test_a_skipped_file_is_sent_over_http(self):
        fid = self.review_file("a.jpg", [101], data=b"a")
        self.con.execute("DELETE FROM review WHERE file_id = ?", (fid,))
        self.con.execute("UPDATE files SET status = ?, reason = ? WHERE id = ?",
                         (STATUS.SKIPPED, REASON.POSSIBLE_MATCH, fid))
        for body in ({}, {"id": -1}, {"id": "1"}, {"id": True}):
            self.assertEqual(self.call("POST", "/api/skipped/upload", body)[0], 400, body)
        self.assertEqual(self.call("POST", "/api/skipped/upload", {"id": fid})[0], 200)
        self.assertEqual(self.call("POST", "/api/skipped/upload", {"id": fid})[0], 409)  # already sent

    def test_bad_requests_are_refused(self):
        for path, body in (("/api/review/same", {}), ("/api/review/same", {"id": 1}), ("/api/review/same", {"id": "x", "flickr_id": 1}),
                           ("/api/review/upload", {"id": True}), ("/api/review/same-all", {"kind": "audio"}),
                           ("/api/review/upload-all", {"kind": 5}), ("/api/problems/interrupted", {}),
                           ("/api/problems/interrupted", {"id": 1, "on_flickr": "yes"})):
            self.assertEqual(self.call("POST", path, body)[0], 400, (path, body))
        self.assertEqual(self.call("POST", "/api/review/upload-all", {})[0], 200)  # nothing waiting is fine

    @unittest.skipUnless(heic.available(), "Pillow isn't installed here")
    def test_the_preview_is_a_picture_or_not_found(self):
        fid = self.review_file("a.jpg", [], data=jpeg_bytes(400, 300))
        status, headers, raw = self.call("GET", f"/api/review/preview?id={fid}")
        self.assertEqual((status, headers["Content-Type"]), (200, "image/jpeg"))
        self.assertTrue(raw.startswith(b"\xff\xd8"))
        self.assertEqual(self.call("GET", "/api/review/preview?id=999999")[0], 404)
        self.assertEqual(self.call("GET", "/api/review/preview")[0], 404)
        self.assertEqual(self.call("GET", "/api/review/preview?id=../../x")[0], 404)

    def test_a_photo_opens_full_size_and_nothing_else_does(self):
        data = b"\xff\xd8" + bytes(500)
        fid = self.review_file("a.jpg", [], data=data)
        video = self.review_file("v.mov", [], kind=KIND.video)
        self.assertEqual([r["can_open"] for r in review.page(self.svc)["rows"]], [True, False])
        status, headers, raw = self.call("GET", f"/api/review/full?id={fid}")
        self.assertEqual((status, headers["Content-Type"], raw), (200, "image/jpeg", data))
        for url in (f"/api/review/full?id={video}", "/api/review/full?id=999999", "/api/review/full"):
            self.assertEqual(self.call("GET", url)[0], 404, url)
        self.con.execute("UPDATE files SET status = ? WHERE id = ?", (STATUS.SKIPPED, fid))  # only files in Review
        self.assertEqual(self.call("GET", f"/api/review/full?id={fid}")[0], 404)

    def test_a_changed_file_cannot_be_opened(self):
        fid = self.review_file("a.jpg", [])
        (self.root / "a.jpg").write_bytes(b"something else")
        self.assertFalse(review.page(self.svc)["rows"][0]["can_open"])
        self.assertIsNone(review.full(self.svc, fid))

    @unittest.skipUnless(heic.available(), "Pillow isn't installed here")
    def test_a_tiff_opens_as_a_full_size_jpeg(self):
        from PIL import Image
        import io
        out = io.BytesIO()
        Image.new("RGB", (900, 600)).save(out, format="TIFF")
        fid = self.review_file("a.tif", [], data=out.getvalue())
        self.con.execute("UPDATE files SET fmt = ? WHERE id = ?", (FORMAT.tiff, fid))
        body, ctype = review.full(self.svc, fid)
        self.assertEqual((ctype, Image.open(io.BytesIO(body)).size), ("image/jpeg", (900, 600)))
        with mock.patch.object(heic, "FULL_MAX_PIXELS", 1000):
            self.assertIsNone(review.full(self.svc, fid))

    def test_the_page_may_load_previews_from_flickrs_image_server_and_nowhere_else(self):
        _s, headers, _b = self.call("GET", "/")
        csp = headers["Content-Security-Policy"]
        self.assertIn("img-src 'self' data: https://live.staticflickr.com;", csp)
        self.assertIn("default-src 'none'", csp)
        self.assertNotIn("connect-src https", csp)

    def test_an_interrupted_upload_is_settled_by_the_user(self):
        fid = self.review_file("a.jpg", [], data=b"a")
        self.con.execute("UPDATE files SET status = ?, reason = ? WHERE id = ?", (STATUS.PROBLEM, REASON.INTERRUPTED, fid))
        got = views.problem_list(self.svc)["files"]
        self.assertEqual([(p["id"], p["interrupted"]) for p in got], [(fid, True)])
        self.assertEqual(self.call("POST", "/api/retry", {"id": fid})[0], 200)
        self.assertEqual(self.con.execute("SELECT status FROM files WHERE id = ?", (fid,)).fetchone()[0], STATUS.PROBLEM)  # Retry leaves it
        self.assertEqual(self.call("POST", "/api/problems/interrupted", {"id": fid, "on_flickr": False})[0], 200)
        self.assertEqual(self.con.execute("SELECT status FROM files WHERE id = ?", (fid,)).fetchone()[0], STATUS.QUEUED)
        self.assertEqual(self.call("POST", "/api/problems/interrupted", {"id": fid, "on_flickr": True})[0], 409)  # already settled

    def test_an_interrupted_upload_that_is_on_flickr_is_skipped(self):
        fid = self.review_file("a.jpg", [], data=b"a")
        self.con.execute("UPDATE files SET status = ?, reason = ? WHERE id = ?", (STATUS.PROBLEM, REASON.INTERRUPTED, fid))
        self.assertEqual(self.call("POST", "/api/problems/interrupted", {"id": fid, "on_flickr": True})[0], 200)
        self.assertEqual(self.con.execute("SELECT status, reason FROM files WHERE id = ?", (fid,)).fetchone(),
                         (STATUS.SKIPPED, REASON.ON_FLICKR))

    def test_no_review_route_can_reach_flickr_or_change_settings(self):
        names = " ".join(sorted(self.svc.dashboard.gets) + sorted(self.svc.dashboard.posts))
        for n in names.split():  # the Backups schedule and the Settings tab are not Review routes
            if n.startswith("/api/settings") or n == "/api/backups/settings":
                names = names.replace(n, "")
        for bad in ("delete", "settings", "replace", "token", "login"):
            self.assertNotIn(bad, names)


if __name__ == "__main__":
    unittest.main()
