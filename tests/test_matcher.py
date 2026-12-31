"""flickrsync.matcher: checking waiting files against the catalog."""
import io
import os
import shutil
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import support  # noqa: F401
from cedarwoodcommon import files
from flickrsync import catalog as K
from flickrsync import db as D
from flickrsync import matcher as M
from flickrsync import scanner as S
from test_metadata import heic, jpeg, tiff, video

ST, RE, WHY = D.STATUS, D.REASON, D.WHY
NOW = 1_800_000_000
OLD = NOW - 86_400
SHOT = "2019:06:02 14:03:11"  # EXIF style
SHOT_FLICKR = "2019-06-02 14:03:11"


def photo(taken=SHOT, width=4032, height=3024, scan=b"\x00" * 64):
    return jpeg(width, height, exif=tiff(original=taken) if taken else None, scan=scan)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.root = self.tmp / "photos"
        self.root.mkdir()
        self.db = D.Database(self.tmp / "data")
        self.addCleanup(self.db.close)
        self.con = self.db.con
        self.cat = K.Catalog(self.db)
        self.cat.set_meta("full_read_t", NOW)
        self.folder = S.add_folder(self.db, str(self.root), D.MODE.WATCHED, NOW)
        self.setting = "review"
        self.pics = {}  # picture address -> the score its comparison gives, or an exception
        self.fetched = []
        self.peer = None
        self.m = M.Matcher(self.db, self.cat, uncertain=lambda: self.setting, fetch=self.fetch, comparer=self.comparer,
                           peer_check=lambda local, now, after=None: self.peer)
        self.n = 0

    def fetch(self, url):
        self.fetched.append(url)
        got = self.pics.get(url)
        if isinstance(got, Exception):
            raise got
        return (404, None) if got is None else (200, str(got).encode())

    @staticmethod
    def comparer(path):
        return lambda data: float(data)

    def make(self, rel, data):
        p = self.root.joinpath(*rel.split("/"))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        os.utime(p, (OLD, OLD))
        return p

    def scan(self):
        S.scan_folder(self.db, self.folder, full=True, now=NOW)

    def flickr(self, fid, **kw):
        d = {"id": fid, "uploaded": 5, "taken": SHOT_FLICKR, "width": 4032, "height": 3024, "format": "jpg",
             "title": "IMG_0001", "server": "srv", "osecret": "sec"}
        d.update(kw)
        self.cat.upsert(d, NOW)

    def row(self, name):
        return self.con.execute(
            "SELECT status, reason, how, flickr_id, taken, width, height, fmt, kind, dup_id, id FROM files "
            "WHERE name = ?", (name,)).fetchone()

    def check(self, **kw):
        self.scan()
        return self.m.check_pending(NOW, **kw)


class CrowdedNameTest(Base):
    """Many Flickr items sharing one name (decision #295)."""

    def crowd(self, n, same_shot=True):
        for i in range(1, n + 1):  # other photos with the file's name, none like it
            self.flickr(i, taken="2015-01-01 10:00:00", width=800, height=600)
        if same_shot:
            self.flickr(999)
        self.make("IMG_0001.jpg", photo())
        self.check()
        return self.row("IMG_0001.jpg")

    def test_a_match_past_forty_same_names_is_found(self):
        row = self.crowd(45)
        self.assertEqual((row[0], row[3]), (ST.SKIPPED, 999))

    def test_a_name_only_match_past_forty_reaches_review(self):
        for i in range(1, 46):
            self.flickr(i, taken="2015-01-01 10:00:00", width=800, height=600)
        self.flickr(999, taken="2016-02-02 10:00:00")  # same name and size in pixels, another date
        self.make("IMG_0001.jpg", photo())
        self.check()
        row = self.row("IMG_0001.jpg")
        self.assertEqual(row[0], ST.REVIEW)
        blob = self.con.execute("SELECT cands FROM review WHERE file_id = ?", (row[10],)).fetchone()[0]
        self.assertEqual(D.unpack_ids(blob), (999,))

    def test_the_real_match_is_found_behind_a_crowd_past_the_cap(self):
        row = self.crowd(K.CANDIDATE_LIMIT + 1)
        self.assertEqual((row[0], row[3]), (ST.SKIPPED, 999))

    def test_a_cut_lookup_with_no_match_goes_to_review(self):
        row = self.crowd(K.CANDIDATE_LIMIT + 1, same_shot=False)
        self.assertEqual(row[0], ST.REVIEW)
        blob = self.con.execute("SELECT cands FROM review WHERE file_id = ?", (row[10],)).fetchone()[0]
        self.assertEqual(len(D.unpack_ids(blob)), M.CUT_SHOWN)
        why = self.con.execute("SELECT why FROM review WHERE file_id = ?", (row[10],)).fetchone()[0]
        self.assertEqual(why, D.WHY.TOO_MANY)

    def test_a_cut_lookup_follows_the_skip_setting(self):
        self.setting = "skip"
        row = self.crowd(K.CANDIDATE_LIMIT + 1, same_shot=False)
        self.assertEqual((row[0], row[1]), (ST.SKIPPED, RE.POSSIBLE_MATCH))

    def test_a_full_lookup_that_left_nothing_out_still_uploads(self):
        row = self.crowd(K.CANDIDATE_LIMIT, same_shot=False)
        self.assertEqual(row[0], ST.QUEUED)

    def test_files_in_review_are_checked_once_more_after_the_change(self):
        self.make("IMG_0001.jpg", photo())
        self.scan()
        self.con.execute("UPDATE files SET status = ?", (ST.REVIEW,))
        self.db.set_state("review_rule", 228)
        self.check()
        self.assertEqual(self.row("IMG_0001.jpg")[0], ST.QUEUED)


class DecisionCheckTest(Base):
    def setUp(self):
        super().setUp()
        self.decision = None
        self.m = M.Matcher(self.db, self.cat, uncertain=lambda: self.setting, fetch=self.fetch,
                           peer_check=lambda local, now, after=None: self.peer if after is None else None, decision_check=lambda sha1: self.decision)

    def hashed(self):
        self.make("IMG_0001.jpg", photo())
        self.scan()
        self.con.execute("UPDATE files SET sha1 = x'11111111111111111111111111111111111111aa'")

    def test_an_earlier_same_decision_skips_the_file(self):
        self.hashed()
        self.decision = (D.DECISION.SAME, 77)
        self.m.check_pending(NOW)
        status, reason, how, fid, *_ = self.row("IMG_0001.jpg")
        self.assertEqual((status, reason, how, fid), (ST.SKIPPED, RE.MARKED_SAME, D.HOW.review, 77))

    def test_an_earlier_upload_decision_beats_a_match_and_another_computer(self):
        self.flickr(77)  # it would be a certain match
        self.peer = (RE.BY_OTHER, "bbbbbb", 5)
        self.hashed()
        self.decision = (D.DECISION.UPLOAD_AGAIN, 77, NOW)
        self.m.check_pending(NOW)
        self.assertEqual(self.row("IMG_0001.jpg")[0], ST.QUEUED)

    def test_without_a_decision_or_fingerprint_nothing_changes(self):
        self.flickr(77)
        self.make("IMG_0001.jpg", photo())
        self.scan()
        self.decision = (D.DECISION.UPLOAD, None)  # no fingerprint known: the hook isn't asked
        self.m.check_pending(NOW)
        self.assertEqual(self.row("IMG_0001.jpg")[0], ST.SKIPPED)


class OutcomeTest(Base):
    def test_waits_until_the_catalog_is_ready(self):
        self.cat.set_meta("full_read_t", 0)
        self.make("IMG_0001.jpg", photo())
        r = self.check()
        self.assertEqual(r.checked, 0)
        self.assertEqual(self.row("IMG_0001.jpg")[0], ST.PENDING)

    def test_nothing_similar_is_queued_and_the_header_is_recorded(self):
        self.make("IMG_0001.jpg", photo())
        r = self.check()
        self.assertEqual((r.checked, r.queued), (1, 1))
        status, reason, how, fid, taken, w, h, fmt, kind, dup, _ = self.row("IMG_0001.jpg")
        self.assertEqual(status, ST.QUEUED)
        self.assertEqual((taken, w, h, fmt, kind), (files.taken_to_seconds(SHOT_FLICKR), 4032, 3024, D.FORMAT.jpg, 0))

    def test_strong_match_is_skipped_as_on_flickr(self):
        self.flickr(77)
        self.make("IMG_0001.jpg", photo())
        r = self.check()
        status, reason, how, fid, *_ = self.row("IMG_0001.jpg")
        self.assertEqual((status, reason, how, fid), (ST.SKIPPED, RE.ON_FLICKR, D.HOW.strong, 77))
        self.assertEqual(r.on_flickr, 1)
        self.assertEqual(self.fetched, [])  # no picture needed

    def test_rotated_local_file_still_matches(self):
        self.flickr(77, width=3024, height=4032)
        self.make("IMG_0001.jpg", photo())
        self.check()
        self.assertEqual(self.row("IMG_0001.jpg")[0], ST.SKIPPED)

    def test_a_date_changed_on_flickr_still_matches_through_the_alias(self):
        self.flickr(77, taken="2020-01-01 00:00:00")
        self.cat.add_alias(77, NOW, taken=files.taken_to_seconds(SHOT_FLICKR))
        self.make("IMG_0001.jpg", photo())
        self.check()
        self.assertEqual(self.row("IMG_0001.jpg")[:2], (ST.SKIPPED, RE.ON_FLICKR))

    def test_tombstone_is_deleted_on_flickr_and_the_user_can_upload_again(self):
        self.flickr(77)
        self.cat.tombstone(77, NOW, "reread")
        self.make("IMG_0001.jpg", photo())
        r = self.check()
        row = self.row("IMG_0001.jpg")
        self.assertEqual((row[0], row[1], r.deleted), (ST.SKIPPED, RE.DELETED, 1))
        self.assertTrue(self.m.decide_upload(row[10], NOW))
        self.assertEqual(self.row("IMG_0001.jpg")[:2], (ST.QUEUED, None))

    def test_a_photo_edited_and_then_deleted_is_still_not_uploaded_again(self):
        self.flickr(77, taken="2020-01-01 00:00:00")
        self.cat.add_alias(77, NOW, taken=files.taken_to_seconds(SHOT_FLICKR))  # its date was edited
        self.cat.tombstone(77, NOW, "app:organizer")  # and then it was deleted
        self.make("IMG_0001.jpg", photo())  # the local original still has the old date
        self.check()
        self.assertEqual(self.row("IMG_0001.jpg")[:2], (ST.SKIPPED, RE.DELETED))

    def test_unsupported_content_is_skipped(self):
        self.make("notes.jpg", b"this is not a picture at all" * 3)
        r = self.check()
        self.assertEqual(self.row("notes.jpg")[:2], (ST.SKIPPED, RE.UNSUPPORTED))
        self.assertEqual(r.unsupported, 1)

    def test_photo_without_a_date_goes_to_review_not_upload(self):
        self.flickr(77, taken=None)
        self.make("IMG_0001.jpg", photo(taken=None))
        self.check()
        self.assertEqual(self.row("IMG_0001.jpg")[0], ST.REVIEW)

    def test_exact_fingerprint(self):
        sha = bytes.fromhex("ab" * 20)
        self.flickr(77, taken="2001-01-01 00:00:00", title="other", machine_tags=f"flickrsync:sha1={'ab' * 20}")
        self.make("IMG_0001.jpg", photo())
        self.scan()
        self.con.execute("UPDATE files SET sha1 = ?", (sha,))
        self.m.check_pending(NOW)
        self.assertEqual(self.row("IMG_0001.jpg")[:4], (ST.SKIPPED, RE.ON_FLICKR, D.HOW.exact, 77))

    def test_other_computer_hook(self):
        self.peer = (RE.BY_OTHER, "AB12CD", 5)
        self.make("IMG_0001.jpg", photo())
        self.scan()
        self.con.execute("UPDATE files SET sha1 = ?", (b"\x01" * 20,))
        r = self.m.check_pending(NOW)
        self.assertEqual(r.by_other, 1)
        self.assertEqual(self.con.execute("SELECT status, reason, peer FROM files").fetchone(),
                         (ST.SKIPPED, RE.BY_OTHER, "AB12CD"))


class UncertainTest(Base):
    def burst(self):
        self.flickr(1, title="IMG_0001")
        self.flickr(2, title="IMG_0002")
        self.make("IMG_0003.jpg", photo())

    def test_burst_goes_to_review_with_its_candidates(self):
        self.burst()
        r = self.check()
        self.assertEqual((self.row("IMG_0003.jpg")[0], r.review), (ST.REVIEW, 1))
        why, cands = self.con.execute("SELECT why, cands FROM review").fetchone()
        self.assertEqual((why, D.unpack_ids(cands)), (WHY.SEVERAL, (1, 2)))

    def test_single_unconfirmed_candidate_and_why(self):
        self.flickr(1, title="Holiday")  # same moment, another name, nothing confirming it
        self.make("IMG_0003.jpg", photo())
        self.check()
        self.assertEqual(self.row("IMG_0003.jpg")[0], ST.REVIEW)
        self.assertEqual(self.con.execute("SELECT why FROM review").fetchone()[0], WHY.UNCONFIRMED)

    def old_namesake(self):
        self.flickr(1, taken="2016-03-01 10:00:00", uploaded=1_460_000_000)
        self.make("IMG_0001.jpg", photo())

    def url(self):
        return M.original_url("srv", "sec", 1, "jpg")

    def test_an_old_namesake_with_another_picture_is_uploaded(self):
        self.old_namesake()
        self.pics[self.url()] = 40.0
        self.check()
        self.assertEqual(self.row("IMG_0001.jpg")[0], ST.QUEUED)
        self.assertEqual(self.fetched, [self.url()])

    def test_the_score_limit_is_twelve(self):
        self.old_namesake()
        self.pics[self.url()] = 11.9
        self.check()
        self.assertEqual(self.row("IMG_0001.jpg")[0], ST.REVIEW)
        self.m = M.Matcher(self.db, self.cat, fetch=self.fetch, comparer=self.comparer)
        self.pics[self.url()] = 12.0
        self.con.execute("UPDATE files SET status = ?", (ST.PENDING,))
        self.m.check_pending(NOW)
        self.assertEqual(self.row("IMG_0001.jpg")[0], ST.QUEUED)

    def test_an_old_namesake_waits_when_the_download_fails(self):
        self.old_namesake()
        self.pics[self.url()] = OSError("HTTP 429")
        r = self.check()
        self.assertEqual((self.row("IMG_0001.jpg")[0], r.deferred, r.checked), (ST.PENDING, 1, 0))
        self.pics[self.url()] = 40.0  # and next time it works
        self.m.check_pending(NOW)
        self.assertEqual(self.row("IMG_0001.jpg")[0], ST.QUEUED)

    def test_with_no_way_to_compare_an_old_namesake_stays_in_review(self):
        for kwargs in ({}, {"fetch": self.fetch, "comparer": lambda path: None},
                       {"fetch": lambda url: (None, None), "comparer": self.comparer}):
            with self.subTest(kwargs=list(kwargs)):
                self.old_namesake()
                self.pics[self.url()] = 40.0
                self.m = M.Matcher(self.db, self.cat, **kwargs)
                self.con.execute("UPDATE files SET status = ?", (ST.PENDING,))
                self.check()
                self.assertEqual(self.row("IMG_0001.jpg")[0], ST.REVIEW)
        self.assertEqual(self.fetched, [])

    def test_a_picture_that_is_not_there_or_has_no_address_stays_in_review(self):
        self.old_namesake()
        self.check()  # the download answers "not there"
        self.assertEqual(self.row("IMG_0001.jpg")[0], ST.REVIEW)
        self.con.execute("UPDATE cat.photos SET osecret = NULL")
        self.con.execute("UPDATE files SET status = ?", (ST.PENDING,))
        self.fetched.clear()
        self.m.check_pending(NOW)
        self.assertEqual((self.row("IMG_0001.jpg")[0], self.fetched), (ST.REVIEW, []))

    def test_a_score_is_downloaded_once_and_again_after_the_file_changes(self):
        self.old_namesake()
        self.pics[self.url()] = 40.0
        self.check()
        self.con.execute("UPDATE files SET status = ?", (ST.PENDING,))
        self.m.check_pending(NOW)
        self.assertEqual(len(self.fetched), 1)
        os.utime(self.root / "IMG_0001.jpg", (OLD - 60, OLD - 60))
        self.con.execute("UPDATE files SET status = ?", (ST.PENDING,))
        self.m.check_pending(NOW)
        self.assertEqual(len(self.fetched), 2)

    def test_the_oldest_scores_are_dropped(self):
        self.old_namesake()
        self.pics[self.url()] = 40.0
        self.check()
        with mock.patch.object(M, "SCORES_MAX", 1):
            self.make("IMG_0001 copy.jpg", photo(scan=b"c"))
            self.flickr(1, title="IMG_0001 copy", taken="2016-03-01 10:00:00", uploaded=1_460_000_000)
            self.check()
        self.assertEqual(len(self.m._scores), 1)

    def test_files_held_under_the_old_rule_are_checked_once_more(self):
        self.old_namesake()
        self.pics[self.url()] = 40.0
        self.scan()
        self.con.execute("UPDATE files SET status = ?", (ST.REVIEW,))
        fid = self.row("IMG_0001.jpg")[10]
        self.con.execute("INSERT INTO review (file_id, t, why, cands) VALUES (?,?,?,?)",
                         (fid, NOW, WHY.UNCONFIRMED, D.pack_ids([1])))
        self.con.execute("INSERT INTO head_sizes (id, size, t) VALUES (1, 5, 5)")
        self.m.check_pending(NOW)
        self.assertEqual(self.row("IMG_0001.jpg")[0], ST.QUEUED)
        self.assertEqual(self.con.execute("SELECT count(*) FROM review").fetchone()[0], 0)
        self.assertEqual(self.con.execute("SELECT count(*) FROM head_sizes").fetchone()[0], 0)
        self.con.execute("UPDATE files SET status = ?", (ST.REVIEW,))
        self.m.check_pending(NOW)
        self.assertEqual(self.row("IMG_0001.jpg")[0], ST.REVIEW)  # only once

    def test_only_a_tombstone_is_similar(self):
        self.flickr(1, title="Holiday")
        self.cat.tombstone(1, NOW, "reread")
        self.make("IMG_0003.jpg", photo())
        self.check()
        self.assertEqual(self.con.execute("SELECT why FROM review").fetchone()[0], WHY.TOMBSTONE)

    def test_skip_setting_skips_as_possible_match_and_keeps_the_candidates(self):
        self.setting = "skip"
        self.burst()
        r = self.check()
        row = self.row("IMG_0003.jpg")
        self.assertEqual((row[0], row[1], row[3], r.possible), (ST.SKIPPED, RE.POSSIBLE_MATCH, 1, 1))
        self.assertEqual(D.unpack_ids(self.con.execute("SELECT cands FROM review").fetchone()[0]), (1, 2))

    def test_switching_the_setting_moves_files_both_ways_and_uploads_nothing(self):
        self.burst()
        self.check()
        self.setting = "skip"
        self.assertEqual(self.m.apply_uncertain_setting(NOW), 1)
        self.assertEqual(self.row("IMG_0003.jpg")[:2], (ST.SKIPPED, RE.POSSIBLE_MATCH))
        self.setting = "review"
        self.assertEqual(self.m.apply_uncertain_setting(NOW), 1)
        self.assertEqual(self.row("IMG_0003.jpg")[:2], (ST.REVIEW, None))
        self.assertEqual(self.con.execute("SELECT count(*) FROM files WHERE status IN (1,2,3)").fetchone()[0], 0)

    def test_decisions_are_the_users_and_only_apply_to_uncertain_files(self):
        self.burst()
        self.make("IMG_0099.jpg", photo(taken="2010:01:01 01:01:01"))
        self.check()
        fid = self.row("IMG_0003.jpg")[10]
        self.assertTrue(self.m.decide_same(fid, 2, NOW))
        self.assertEqual(self.row("IMG_0003.jpg")[:4], (ST.SKIPPED, RE.MARKED_SAME, D.HOW.review, 2))
        self.assertEqual(self.con.execute("SELECT count(*) FROM review").fetchone()[0], 0)
        queued = self.row("IMG_0099.jpg")
        self.assertEqual(queued[0], ST.QUEUED)
        self.assertFalse(self.m.decide_same(queued[10], 1, NOW))  # not in Review
        self.assertFalse(self.m.decide_upload(queued[10], NOW))
        self.assertFalse(self.m.decide_upload(99999, NOW))


class AddressTest(Base):
    def test_a_lookalike_of_the_same_date_goes_to_review_with_no_download(self):
        self.flickr(77, title="Holiday")
        self.make("IMG_0001.jpg", photo())
        self.check()
        self.assertEqual((self.row("IMG_0001.jpg")[0], self.fetched), (ST.REVIEW, []))

    def test_original_url(self):
        self.assertEqual(M.original_url("s", "o", 5, "png"), "https://live.staticflickr.com/s/5_o_o.png")
        self.assertIsNone(M.original_url(None, "o", 5, "png"))


class KindsTest(Base):
    def test_heic_matches_flickrs_converted_jpeg(self):
        self.flickr(5, title="Something else", format="jpg")
        self.make("IMG_0042.HEIC", heic(exif=tiff(original=SHOT)))
        self.check()
        self.assertEqual(self.row("IMG_0042.HEIC")[:4], (ST.SKIPPED, RE.ON_FLICKR, D.HOW.heic, 5))

    def test_video_within_the_time_zone_window(self):
        utc = files.taken_to_seconds(SHOT_FLICKR) + 5 * 3600
        self.flickr(9, media="video", title="MVI_0001", width=1920, height=1080, format="mov")
        self.make("MVI_0001.mov", video(brand=b"qt  ", created=utc))
        self.check()
        self.assertEqual(self.row("MVI_0001.mov")[:4], (ST.SKIPPED, RE.ON_FLICKR, D.HOW.video, 9))

    def assert_heic_kept(self):
        heic_row, jpg_row = self.row("IMG_0042.HEIC"), self.row("IMG_0042.JPG")
        self.assertEqual(heic_row[0], ST.QUEUED)
        self.assertEqual((jpg_row[0], jpg_row[1], jpg_row[9]), (ST.SKIPPED, RE.LOCAL_COPY, heic_row[10]))

    def test_heic_and_jpg_twins_keep_the_heic(self):
        self.make("IMG_0042.JPG", photo())  # the JPG has the lower file ID
        self.make("IMG_0042.HEIC", heic(exif=tiff(original=SHOT)))
        r = self.check()
        self.assert_heic_kept()
        self.assertEqual(r.twins, 1)

    def test_a_queued_jpg_gives_way_to_a_heic_found_later(self):
        self.make("IMG_0042.JPG", photo())
        self.check()
        self.assertEqual(self.row("IMG_0042.JPG")[0], ST.QUEUED)
        self.make("IMG_0042.HEIC", heic(exif=tiff(original=SHOT)))
        self.check()
        self.assert_heic_kept()

    def test_a_jpg_already_uploading_stays_and_the_heic_is_skipped(self):
        self.make("IMG_0042.JPG", photo())
        self.check()
        self.con.execute("UPDATE files SET status = ?", (ST.UPLOADING,))
        self.make("IMG_0042.HEIC", heic(exif=tiff(original=SHOT)))
        self.check()
        jpg_row, heic_row = self.row("IMG_0042.JPG"), self.row("IMG_0042.HEIC")
        self.assertEqual((jpg_row[0], heic_row[0], heic_row[1], heic_row[9]), (ST.UPLOADING, ST.SKIPPED, RE.LOCAL_COPY, jpg_row[10]))

    def test_a_jpg_that_has_uploaded_but_isnt_in_the_library_list_yet_still_counts_as_a_twin(self):
        self.make("IMG_0042.JPG", photo())
        self.check()
        self.con.execute("UPDATE files SET status = ?, flickr_id = 77", (ST.UPLOADED,))
        self.make("IMG_0042.HEIC", heic(exif=tiff(original=SHOT)))
        self.check()
        jpg_row, heic_row = self.row("IMG_0042.JPG"), self.row("IMG_0042.HEIC")
        self.assertEqual((jpg_row[0], heic_row[0], heic_row[1], heic_row[9]), (ST.UPLOADED, ST.SKIPPED, RE.LOCAL_COPY, jpg_row[10]))

    def test_a_jpg_whose_upload_was_never_confirmed_still_counts_as_a_twin(self):
        self.make("IMG_0042.JPG", photo())
        self.check()
        self.con.execute("UPDATE files SET status = ?, reason = ?", (ST.PROBLEM, RE.INTERRUPTED))
        self.make("IMG_0042.HEIC", heic(exif=tiff(original=SHOT)))
        self.check()
        heic_row = self.row("IMG_0042.HEIC")
        self.assertEqual((heic_row[0], heic_row[1]), (ST.SKIPPED, RE.LOCAL_COPY))

    def test_uploaded_twin_lookup_uses_its_own_index(self):
        plan = " ".join(r[3] for r in self.con.execute(
            f"EXPLAIN QUERY PLAN SELECT id, fmt, width, height, name FROM files WHERE status = {ST.UPLOADED} "
            "AND taken = ? AND id != ?", (1, 2)))
        self.assertIn("files_uploaded", plan)
        self.assertNotIn("SCAN files", plan)

    def test_different_shots_are_not_twins(self):
        self.make("A.HEIC", heic(exif=tiff(original=SHOT)))
        self.make("B.JPG", photo(taken="2019:06:02 14:03:12"))
        self.check()
        self.assertEqual(self.con.execute("SELECT count(*) FROM files WHERE status = ?", (ST.QUEUED,)).fetchone()[0], 2)


class DriveTest(Base):
    def test_an_unplugged_folder_is_deferred_and_others_still_get_checked(self):
        other = self.tmp / "usb"
        other.mkdir()
        usb = S.add_folder(self.db, str(other), D.MODE.WATCHED, NOW)
        (other / "A.jpg").write_bytes(photo(taken="2001:01:01 01:01:01"))
        os.utime(other / "A.jpg", (OLD, OLD))
        S.scan_folder(self.db, usb, full=True, now=NOW)
        self.make("B.jpg", photo(taken="2002:02:02 02:02:02"))
        self.scan()
        shutil.rmtree(other)
        r = self.m.check_pending(NOW)
        self.assertEqual((r.checked, r.deferred, r.unavailable_folders), (1, 1, {usb}))
        self.assertEqual(self.row("A.jpg")[0], ST.PENDING)
        self.assertEqual(self.row("B.jpg")[0], ST.QUEUED)

    def test_limit_and_stop(self):
        for i in range(5):
            self.make(f"{i}.jpg", photo(taken=f"2010:01:0{i + 1} 00:00:00"))
        self.scan()
        self.assertEqual(self.m.check_pending(NOW, limit=2).checked, 2)
        self.assertEqual(self.m.check_pending(NOW, stop=lambda: True).checked, 0)
        self.assertEqual(self.m.check_pending(NOW).checked, 3)

    def test_local_files_are_only_read(self):
        p = self.make("IMG_0001.jpg", photo())
        before = (p.read_bytes(), p.stat().st_mtime)
        self.check()
        self.assertEqual((p.read_bytes(), p.stat().st_mtime), before)
        self.assertEqual(sorted(os.listdir(self.root)), ["IMG_0001.jpg"])

    def test_twin_lookup_uses_the_work_index(self):
        plan = " ".join(r[3] for r in self.con.execute(
            f"EXPLAIN QUERY PLAN SELECT id, fmt, width, height, name FROM files WHERE status <= {D.WORKING_MAX} AND status = {ST.QUEUED} "
            "AND taken = ? AND id != ?", (1, 2)))
        self.assertIn("files_work", plan)
        self.assertNotIn("SCAN files", plan)


class DryRunTest(Base):
    def snapshot(self):
        return (self.con.execute("SELECT id, status, status_t, reason, sha1 FROM files ORDER BY id").fetchall(),
                self.con.execute("SELECT count(*) FROM upload_stats").fetchone()[0])

    def test_says_what_would_happen_and_changes_nothing(self):
        self.flickr(77)
        self.make("IMG_0001.jpg", photo())
        self.make("new.jpg", photo(taken="2019:01:02 03:04:05", scan=b"other" * 30))
        self.scan()
        before = self.snapshot()
        items = {os.path.basename(i.path): i for i in self.m.dry_run(NOW)}
        self.assertEqual(self.snapshot(), before)  # no status, fingerprint or statistic written
        self.assertEqual(items["IMG_0001.jpg"].what, "Would be skipped: Already on Flickr")
        self.assertFalse(items["IMG_0001.jpg"].would_upload)
        self.assertEqual(items["new.jpg"].what, "Would be claimed, then uploaded")
        self.assertTrue(items["new.jpg"].would_upload)

    def test_uncertain_files_would_go_to_review(self):
        self.flickr(77, title="other", width=3000, height=2000)
        self.make("IMG_0001.jpg", photo(width=4032, height=3024))
        self.scan()
        self.sizes = {}
        got = self.m.dry_run(NOW)
        self.assertEqual(len(got), 1)
        self.assertFalse(got[0].would_upload)

    def test_waits_for_the_catalog_and_reports_an_unreadable_file(self):
        self.make("IMG_0001.jpg", photo())
        self.scan()
        (self.root / "IMG_0001.jpg").unlink()
        self.assertEqual(self.m.dry_run(NOW)[0].what, "Can't be read now (drive not connected?)")
        self.cat.set_meta("full_read_t", 0)
        self.assertEqual(self.m.dry_run(NOW), [])

    def test_at_most_the_limit_spread_over_the_files(self):
        for i in range(12):
            self.make(f"p{i:02}.jpg", photo(taken=f"2019:01:{i + 1:02} 03:04:05", scan=bytes([i]) * 50))
        self.scan()
        got = self.m.dry_run(NOW, limit=4)
        self.assertEqual(len(got), 4)
        self.assertEqual(len({i.path for i in got}), 4)

    def test_finished_files_still_show_the_rules(self):
        self.make("IMG_0001.jpg", photo())
        self.check()
        self.con.execute("UPDATE files SET status = ?", (ST.UPLOADED,))
        self.assertEqual(len(self.m.dry_run(NOW)), 1)


class UnreadableFiles(Base):
    """A file the first check can't open is counted, then shown as a Problem (decision #162)."""

    def setUp(self):
        super().setUp()
        self.m = M.Matcher(self.db, self.cat)
        self.bad = set()
        real = M.metadata.read_media

        def read_media(path):
            if os.path.basename(path) in self.bad:
                raise PermissionError(13, "Permission denied")
            return real(path)
        patch = mock.patch.object(M.metadata, "read_media", read_media)
        patch.start()
        self.addCleanup(patch.stop)

    def add(self, *names):
        for i, name in enumerate(names):
            self.make(name, photo(taken=f"2010:01:01 00:00:{i:02d}", scan=name.encode()))
        self.scan()

    def give_up(self, start=NOW):
        for i in range(M.UNREAD_TRIES):
            self.m.check_pending(start + i * 3600)

    def test_unreadable_files_dont_use_up_the_pass(self):
        names = [f"bad{i}.jpg" for i in range(5)]
        self.add(*names, "good.jpg")
        self.bad = set(names)
        r = self.m.check_pending(NOW, limit=2)
        self.assertEqual((r.unreadable, r.checked), (5, 1))
        self.assertEqual(self.row("good.jpg")[0], ST.QUEUED)

    def test_it_waits_then_is_a_problem_and_comes_back_after_retry(self):
        self.add("bad.jpg")
        self.bad = {"bad.jpg"}
        self.assertEqual(self.m.check_pending(NOW).unreadable, 1)
        self.assertEqual(self.m.check_pending(NOW + M.UNREAD_FIRST_S - 1).unreadable, 0)
        for round_ in (1, 2):  # the second is after Retry, with the file still unreadable
            self.give_up(NOW + round_ * 86400)
            self.assertEqual(self.row("bad.jpg")[0], ST.PROBLEM)
            self.con.execute("UPDATE files SET status = ?", (ST.PENDING,))  # what Retry does
        detail = self.con.execute("SELECT detail FROM events ORDER BY id DESC").fetchone()[0]
        self.assertEqual(detail, "bad.jpg: This file can't be read: Permission denied")

    def test_a_read_that_works_forgets_the_failures(self):
        self.add("a.jpg")
        self.bad = {"a.jpg"}
        self.m.check_pending(NOW)
        self.bad = set()
        self.assertEqual(self.m.check_pending(NOW + M.UNREAD_FIRST_S).checked, 1)
        self.assertEqual(len(self.m.unread), 0)

    def test_a_file_deleted_before_the_check_leaves_quietly(self):
        self.add("a.jpg", "b.jpg")
        (self.root / "a.jpg").unlink()
        r = self.m.check_pending(NOW)
        self.assertEqual((r.vanished, r.checked, self.row("a.jpg")), (1, 1, None))
        self.assertEqual(self.con.execute("SELECT count(*) FROM events").fetchone()[0], 0)

    def test_a_drive_that_is_away_never_makes_problems(self):
        self.add("a.jpg")
        (self.root / "a.jpg").rename(self.tmp / "a.jpg")  # an empty mount folder left behind
        self.give_up()
        self.assertEqual((self.row("a.jpg")[0], len(self.m.unread)), (ST.PENDING, 0))
        self.root.rmdir()  # and no folder at all
        self.give_up()
        self.assertEqual((self.row("a.jpg")[0], len(self.m.unread)), (ST.PENDING, 0))

    def test_a_file_skipped_while_its_read_failed_stays_skipped(self):
        self.add("a.jpg")
        self.con.execute("UPDATE files SET status = ?", (ST.SKIPPED,))
        self.m._unreadable(self.row("a.jpg")[10], NOW, 1, "a.jpg", PermissionError(13, "Permission denied"))
        self.assertEqual(self.row("a.jpg")[0], ST.SKIPPED)
        self.assertEqual(self.con.execute("SELECT count(*) FROM events").fetchone()[0], 0)

    def test_with_no_room_to_count_a_file_its_folder_waits(self):
        self.add("bad.jpg")  # scanned first, so checked first: folder listing order differs between systems
        self.add("good.jpg")
        self.bad = {"bad.jpg"}
        self.m.unread.failed(901, NOW)
        with mock.patch.object(M, "UNREAD_MAX", 1):
            r = self.m.check_pending(NOW)
            self.assertEqual((r.unreadable, r.checked, len(self.m.unread)), (1, 0, 1))
            later = NOW + M.UNREAD_FIRST_S + M.UNREAD_STALE_S + 1  # the other entry is long overdue
            self.assertEqual(self.m.check_pending(later).checked, 1)


class ClassifyTest(Base):
    """``Matcher.classify``: the same decision as a check, for a file with no record, changing nothing (decision #182)."""

    def local(self, name="IMG_0001.jpg", taken=SHOT_FLICKR, size=1234):
        return M.Local(kind="photo", name=name, format="jpg", width=4032, height=3024,
                       taken=files.taken_to_seconds(taken), size=size)

    def snapshot(self):
        return [self.con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("files", "review", "events")]

    def test_it_says_what_a_check_would_say(self):
        self.flickr(1)
        status, extra = self.m.classify(self.local(), NOW)
        self.assertEqual((status, extra["reason"], extra["flickr_id"]), (ST.SKIPPED, RE.ON_FLICKR, 1))
        self.assertEqual(self.m.classify(self.local(name="other.jpg", taken="2001-01-01 00:00:00"), NOW)[0], ST.QUEUED)

    def old_namesake(self):
        self.flickr(2, taken="2016-03-01 10:00:00", uploaded=1_460_000_000)
        self.pics[M.original_url("srv", "sec", 2, "jpg")] = 40.0

    def test_it_downloads_no_picture_and_writes_nothing(self):
        self.old_namesake()
        before = self.snapshot()
        status, extra = self.m.classify(self.local(), NOW)
        self.assertEqual((status, extra["review"][1]), (ST.REVIEW, (2,)))
        self.assertEqual(self.fetched, [])
        self.assertEqual(self.snapshot(), before)

    def test_a_check_with_a_path_would_have_downloaded(self):
        self.old_namesake()
        path = str(self.make("IMG_0001.jpg", photo()))
        self.m._decide(self.local(), 0, NOW, M.CheckResult(), twins=False, path=path)
        self.assertEqual(len(self.fetched), 1)  # so the test above does prove classify stays off the network


class BackOffTest(Base):
    def namesakes(self, n):
        for i in range(1, n + 1):
            self.flickr(i, title=f"IMG_{i:04}", taken="2016-03-01 10:00:00", uploaded=1_460_000_000)
            self.make(f"IMG_{i:04}.jpg", photo(taken=f"2019:06:02 14:03:{i:02}"))

    def url(self, i):
        return M.original_url("srv", "sec", i, "jpg")

    def test_three_failures_stop_the_downloads_for_a_while(self):
        self.namesakes(8)
        self.pics = {self.url(i): OSError("offline") for i in range(1, 9)}
        self.check()
        self.assertEqual(len(self.fetched), M.FAILS_TO_HOLD)
        self.m.check_pending(NOW + M.HOLD_S - 1)
        self.assertEqual(len(self.fetched), M.FAILS_TO_HOLD)
        self.m.check_pending(NOW + M.HOLD_S)
        self.assertEqual(len(self.fetched), 2 * M.FAILS_TO_HOLD)

    def test_too_many_requests_stops_them_at_once_for_as_long_as_asked(self):
        self.namesakes(3)
        busy = OSError("HTTP 429")
        busy.retry_after = 900
        self.pics = {self.url(i): busy for i in range(1, 4)}
        self.check()
        self.m.check_pending(NOW + 899)
        self.assertEqual(len(self.fetched), 1)
        self.m.check_pending(NOW + 900)
        self.assertEqual(len(self.fetched), 2)

    def test_a_picture_that_always_fails_goes_to_review(self):
        self.namesakes(1)
        broken = OSError("HTTP 500")
        broken.status = 500
        self.pics = {self.url(1): broken}
        self.scan()
        for i in range(M.BAD_PICTURE_TRIES + 1):
            self.m.check_pending(NOW + i * M.HOLD_S)
        self.assertEqual(self.row("IMG_0001.jpg")[0], ST.REVIEW)
        self.assertEqual(len(self.fetched), M.BAD_PICTURE_TRIES)

    def test_a_stop_between_downloads_leaves_the_file_waiting(self):
        self.namesakes(1)
        self.pics = {self.url(1): 40.0}
        self.scan()
        calls = iter([False, True])
        self.m.check_pending(NOW, stop=lambda: next(calls, True))
        self.assertEqual((self.row("IMG_0001.jpg")[0], self.fetched), (ST.PENDING, []))

    def test_a_long_pass_that_downloads_ends_early(self):
        self.namesakes(3)
        self.pics = {self.url(i): 40.0 for i in range(1, 4)}
        with mock.patch.object(M, "PASS_S", 0):
            self.assertEqual(self.check().checked, 1)


@unittest.skipUnless(M.pictures.heic.available(), "pillow and pillow-heif aren't installed")
class RealPictureTest(Base):
    def test_the_first_check_and_the_recheck_compare_the_real_file(self):
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (4032, 3024), "white")
        ImageDraw.Draw(img).rectangle([0, 0, 2000, 900], fill="black")
        path = self.root / "IMG_0001.jpg"
        img.save(path, exif=self.exif())
        os.utime(path, (OLD, OLD))
        out = io.BytesIO()
        img.resize((1024, 768)).save(out, "JPEG")
        self.flickr(1, taken="2016-03-01 10:00:00", uploaded=1_460_000_000)
        self.m = M.Matcher(self.db, self.cat, fetch=lambda url: (200, out.getvalue()))
        self.check()
        fid = self.row("IMG_0001.jpg")[10]
        self.assertEqual(self.row("IMG_0001.jpg")[0], ST.REVIEW)
        self.con.execute("UPDATE files SET status = ?", (ST.QUEUED,))
        with self.assertLogs("flickrsync.matcher", "INFO") as logged:
            self.m._scores.clear()
            self.assertEqual(self.m.recheck(fid, b"\x01" * 20, NOW), ST.REVIEW)
        self.assertIn("score=0.", logged.output[0])

    @staticmethod
    def exif():
        from PIL import Image
        exif = Image.Exif()
        exif.get_ifd(0x8769)[0x9003] = SHOT
        return exif.tobytes()


class NotesTest(Base):
    """Decision #227: the evidence behind a risky decision is logged and kept in ``match_notes``."""
    URL = "https://live.staticflickr.com/srv/77_sec_o.jpg"

    def notes(self):
        return self.con.execute("SELECT file_id, rule, cand, width, height, ssrc, ruled, ncands, size "
                                "FROM match_notes").fetchall()

    def similar(self):
        self.flickr(77, title="Holiday")
        self.make("IMG_0001.jpg", photo())
        self.size = (self.root / "IMG_0001.jpg").stat().st_size

    def deleted(self, size):
        self.cat.tombstone(77, NOW, "reread")
        self.con.execute("UPDATE cat.tombstones SET size = ?", (size,))

    def test_a_file_in_review_has_a_note_and_a_log_line(self):
        self.similar()
        with self.assertLogs("flickrsync.matcher", "INFO") as logged:
            self.check()
        fid = self.row("IMG_0001.jpg")[10]
        self.assertEqual(self.notes(), [(fid, 0, 77, 4032, 3024, D.SIZE_SOURCE.NONE, 0, 1, None)])
        line = logged.output[0]
        self.assertIn('name="IMG_0001.jpg"', line)
        self.assertIn("cand=77", line)
        self.assertIn(f"local_size={self.size}", line)
        self.assertNotIn("sec", line)  # no address or secret

    def test_each_comparison_is_logged_without_the_address(self):
        self.flickr(1, taken="2016-03-01 10:00:00", uploaded=1_460_000_000)
        self.make("IMG_0001.jpg", photo())
        self.pics[M.original_url("srv", "sec", 1, "jpg")] = 40.0
        with self.assertLogs("flickrsync.matcher", "INFO") as logged:
            self.check()
        self.assertEqual(logged.output[0].split(":", 2)[2], "picture item=1 status=200 bytes=4 score=40.0")
        self.assertNotIn("sec", " ".join(logged.output))

    def test_a_file_skipped_by_size_has_a_note_with_its_rule(self):
        self.similar()
        self.deleted(self.size)
        self.check()
        self.assertEqual(self.row("IMG_0001.jpg")[2], D.HOW.size)
        note = self.notes()[0]
        self.assertEqual((note[1], note[2], note[5], note[8]), (D.HOW.size, 77, D.SIZE_SOURCE.REMEMBERED, self.size))

    def test_a_skip_as_possible_match_has_a_note(self):
        self.setting = "skip"
        self.similar()
        self.check()
        self.assertEqual(self.row("IMG_0001.jpg")[:2], (ST.SKIPPED, RE.POSSIBLE_MATCH))
        self.assertEqual(len(self.notes()), 1)

    def test_an_upload_after_a_picture_ruled_one_out_has_a_note(self):
        self.flickr(1, taken="2016-03-01 10:00:00", uploaded=1_460_000_000)
        self.make("IMG_0001.jpg", photo())
        self.pics[M.original_url("srv", "sec", 1, "jpg")] = 40.0
        with self.assertLogs("flickrsync.matcher", "INFO"):
            self.check()
        self.assertEqual(self.row("IMG_0001.jpg")[0], ST.QUEUED)
        fid = self.row("IMG_0001.jpg")[10]
        note = self.notes()
        self.assertEqual((note[0][0], note[0][1], note[0][2], note[0][6]), (fid, 0, 1, 1))

    def test_a_clear_match_and_a_new_file_have_no_note(self):
        self.flickr(1, title="IMG_0001")
        self.make("IMG_0001.jpg", photo())
        self.make("IMG_0002.jpg", photo(taken="2020:01:01 10:00:00"))
        self.check()
        self.assertEqual((self.row("IMG_0001.jpg")[0], self.row("IMG_0002.jpg")[0]), (ST.SKIPPED, ST.QUEUED))
        self.assertEqual(self.notes(), [])

    def test_a_note_goes_when_the_file_is_checked_again_and_is_clear(self):
        self.similar()
        self.check()
        self.assertEqual(len(self.notes()), 1)
        self.flickr(77, title="IMG_0001")  # now a strong match
        self.con.execute("UPDATE files SET status = ?", (ST.PENDING,))
        self.m.check_pending(NOW + 1)
        self.assertEqual(self.row("IMG_0001.jpg")[0], ST.SKIPPED)
        self.assertEqual(self.notes(), [])

    def test_a_note_goes_with_its_file(self):
        self.similar()
        self.check()
        self.con.execute("DELETE FROM files")
        self.assertEqual(self.notes(), [])

    def test_the_oldest_notes_go_above_the_limit(self):
        self.similar()
        self.check()
        self.m._notes_written = 0  # the first write after a start checks the limit
        with mock.patch.object(M, "MATCH_NOTES_MAX", 0):
            self.m._record_note(1, "x.jpg", NOW + 5, ST.REVIEW, dict(
                rule=0, cand=1, width=1, height=1, taken=1, size=1, ssrc=0, ruled=0, ncands=1, how="review",
                local_size=1, local_width=1, local_height=1, local_taken=1))
        self.assertEqual(self.notes(), [])

    def test_a_dry_run_and_a_lookup_of_an_unknown_file_write_no_note(self):
        self.similar()
        self.scan()
        self.m.dry_run(NOW)
        self.assertEqual(self.notes(), [])
        local = M.Local(kind="photo", name="IMG_0001.jpg", format="jpg", width=4032, height=3024,
                        taken=M.metadata.read_media(str(self.root / "IMG_0001.jpg")).taken, size=self.size)
        status, extra = self.m.classify(local, NOW)
        self.assertEqual((status, "note" in extra), (ST.REVIEW, False))
        self.assertEqual(self.notes(), [])


if __name__ == "__main__":
    unittest.main()
