"""flickrcommon.match: the duplicate-matching rules."""
import hashlib
import unittest

import support  # noqa: F401
from cedarwoodcommon.files import taken_to_seconds as ts
from flickrcommon import match as M
from flickrcommon.match import Candidate, Local

T = ts("2019-06-02 14:03:11")
SHA = hashlib.sha1(b"a").digest()


def photo(**kw):
    base = dict(kind="photo", name="IMG_3310.JPG", format="jpg", width=4032, height=3024, taken=T, size=3_000_000)
    base.update(kw)
    return Local(**base)


def item(id, **kw):
    base = dict(media="photo", taken=T, width=4032, height=3024, format="jpg", title="IMG_3310")
    base.update(kw)
    return Candidate(id, **base)


class NormaliseTest(unittest.TestCase):
    def test_names_and_formats(self):
        self.assertEqual(M.norm_name(" IMG_3310.JPG "), "img_3310")
        self.assertEqual(M.norm_name("IMG_3310"), "img_3310")
        self.assertEqual(M.norm_name("Holiday 2019.v2"), "holiday 2019.v2")
        self.assertEqual(M.norm_name("Holiday 2019.v2.jpg"), "holiday 2019.v2")
        self.assertEqual(M.norm_name(".jpg"), ".jpg")
        self.assertEqual(M.norm_name("Straße"), "strasse")
        self.assertIsNone(M.norm_name("  "))
        self.assertEqual(M.norm_format("JPEG"), "jpg")
        self.assertEqual(M.norm_format(".heif"), "heic")
        self.assertIsNone(M.norm_format(""))


class PhotoRulesTest(unittest.TestCase):
    def test_none(self):
        self.assertEqual(M.match(photo(), []).how, M.NONE)
        self.assertEqual(M.match(photo(), [item(1, taken=T + 1, title="other")]).how, M.NONE)

    def test_exact_beats_everything(self):
        r = M.match(photo(sha1=SHA), [item(1), item(2, sha1=SHA, title="renamed", taken=None)])
        self.assertEqual((r.how, r.id, r.deleted), (M.EXACT, 2, False))

    def test_strong_either_orientation(self):
        r = M.match(photo(width=3024, height=4032), [item(1), item(2, title="IMG_3311")])
        self.assertEqual((r.how, r.id), (M.STRONG, 1))

    def test_strong_needs_exactly_one(self):
        r = M.match(photo(), [item(1), item(2)])
        self.assertEqual(r.how, M.REVIEW)
        self.assertEqual(set(r.similar), {1, 2})
        self.assertEqual(r.need_looks, ())  # the same date: no picture is needed

    def test_a_recorded_size_confirms_one(self):
        r = M.match(photo(), [item(1, size=3_000_000), item(2, size=2_999_999)])
        self.assertEqual((r.how, r.id), (M.SIZE, 1))
        r = M.match(photo(), [item(1, size=3_000_000), item(2, size=3_000_000)])  # identical sizes: the user decides
        self.assertEqual((r.how, r.need_looks), (M.REVIEW, ()))
        self.assertEqual(M.match(photo(), [item(1), item(2, size=5)]).how, M.REVIEW)

    def test_burst_and_edited_copies(self):
        burst = [item(1, title="IMG_3309"), item(2, title="IMG_3310"), item(3, title="IMG_3311")]
        self.assertEqual(M.match(photo(), burst).id, 2)  # the burst frame with this name
        edited = photo(name="IMG_3310-edit.jpg", width=2000, height=1500, size=900_000)
        r = M.match(edited, [item(1, size=3_000_000)])
        self.assertEqual(r.how, M.REVIEW)  # same date, other size: never a silent skip

    def test_date_granularity_and_missing_data(self):
        self.assertNotEqual(M.match(photo(), [item(1, taken_gran=4)]).how, M.STRONG)
        r = M.match(photo(taken=None), [item(1, size=3_000_000)])
        self.assertEqual((r.how, r.id), (M.SIZE, 1))  # name + dims made it similar; size confirmed
        self.assertEqual(M.match(photo(width=None), [item(1)]).how, M.REVIEW)
        self.assertEqual(M.match(photo(format="png"), [item(1)]).how, M.REVIEW)

    def test_aliases(self):
        old = ts("2019-06-02 08:03:11")
        c = item(1, taken=T + 6 * 3600, title="Beach", alias_taken=(T,), alias_titles=("IMG_3310",))
        self.assertEqual(M.match(photo(), [c]).how, M.STRONG)
        c = item(1, taken=old, title="Beach")
        self.assertEqual(M.match(photo(), [c]).how, M.NONE)

    def test_heic_counts_as_jpg(self):
        heic = photo(name="IMG_8812.HEIC", format="heic")
        r = M.match(heic, [item(1, title="Fall colours")])  # title changed: still one date+dims candidate
        self.assertEqual((r.how, r.id), (M.HEIC, 1))
        self.assertEqual(M.match(heic, [item(1, title="IMG_8812")]).how, M.STRONG)
        self.assertEqual(M.match(heic, [item(1, title="a"), item(2, title="b")]).how, M.REVIEW)

    def test_a_tombstones_recorded_size_is_used(self):
        r = M.match(photo(), [Candidate(5, "photo", taken=T, deleted=True, size=3_000_000)])
        self.assertEqual((r.how, r.id, r.deleted, r.need_looks), (M.SIZE, 5, True, ()))


class NameOnlyOtherDateTest(unittest.TestCase):
    """Decision #220: same name and pixel size, but dated more than 48 hours away."""

    FAR = T - 900 * 86400

    def old(self, id=1, **kw):
        kw.setdefault("taken", self.FAR)
        kw.setdefault("uploaded", self.FAR + 90 * 86400)
        return item(id, **kw)

    def test_the_picture_is_asked_for_first(self):
        r = M.match(photo(), [self.old()])
        self.assertEqual((r.how, r.need_looks), (M.REVIEW, (1,)))

    def test_a_picture_that_looks_the_same_is_reviewed_never_skipped(self):
        r = M.match(photo(), [self.old()], {1: False})
        self.assertEqual((r.how, r.similar, r.need_looks), (M.REVIEW, (1,), ()))

    def test_a_different_picture_rules_it_out(self):
        r = M.match(photo(), [self.old()], {1: True})
        self.assertEqual((r.how, r.ruled), (M.NONE, (1,)))

    def test_a_recorded_size_is_used_first(self):
        r = M.match(photo(), [self.old(size=5)])
        self.assertEqual((r.how, r.need_looks, r.ruled), (M.NONE, (), (1,)))
        r = M.match(photo(), [self.old(size=3_000_000)])
        self.assertEqual((r.how, r.similar, r.need_looks), (M.REVIEW, (1,), ()))

    def test_near_or_unknown_dates_stay_in_review(self):
        for kw in (dict(taken=T + 48 * 3600, uploaded=T + 90 * 86400), dict(taken=None), dict(taken_gran=4),
                   dict(uploaded=self.FAR + 14 * 3600)):
            self.assertEqual(M.match(photo(), [self.old(**kw)], {1: True}).how, M.REVIEW, kw)
        self.assertEqual(M.match(photo(taken=None), [self.old()], {1: True}).how, M.REVIEW)

    def test_just_past_the_limits_rules_it_out(self):
        for kw in (dict(taken=T + 48 * 3600 + 1, uploaded=T + 90 * 86400), dict(uploaded=self.FAR + 14 * 3600 + 1)):
            self.assertEqual(M.match(photo(), [self.old(**kw)], {1: True}).how, M.NONE, kw)

    def test_a_near_alias_keeps_it(self):
        self.assertEqual(M.match(photo(), [self.old(alias_taken=(T + 3600,))], {1: True}).how, M.REVIEW)

    def test_tombstones_are_matched_as_before(self):
        r = M.match(photo(), [self.old(deleted=True, uploaded=None, size=5)])
        self.assertEqual((r.how, r.similar), (M.REVIEW, (1,)))
        r = M.match(photo(), [self.old(deleted=True, uploaded=None, size=3_000_000)])
        self.assertEqual((r.how, r.deleted), (M.SIZE, True))

    def test_beyond_the_limit_stays_in_review(self):
        self.assertEqual(M.MAX_COMPARES, 100)
        many = [self.old(i) for i in range(1, 104)]
        r = M.match(photo(), many)
        self.assertEqual(r.need_looks, tuple(range(1, 101)))
        r = M.match(photo(), many, {i: True for i in r.need_looks})
        self.assertEqual((r.how, r.similar, r.need_looks, len(r.ruled)), (M.REVIEW, (101, 102, 103), (), 100))

    def test_the_closest_dates_are_compared_first(self):
        many = [self.old(i, taken=self.FAR - i * 86400) for i in range(1, 8)] + [self.old(8, taken=self.FAR + 86400)]
        self.assertEqual(M.match(photo(), many).need_looks, (8, 1, 2, 3, 4, 5, 6, 7))

    def test_a_same_date_candidate_of_equal_recorded_size_still_wins(self):
        near = item(20, title="other", size=3_000_000)
        r = M.match(photo(), [self.old(), near], {1: True})
        self.assertEqual((r.how, r.id), (M.SIZE, 20))


class TombstoneTest(unittest.TestCase):
    def test_deleted_on_flickr(self):
        r = M.match(photo(), [item(9, deleted=True)])
        self.assertEqual((r.how, r.id, r.deleted), (M.STRONG, 9, True))
        r = M.match(photo(sha1=SHA), [item(9, deleted=True, sha1=SHA)])
        self.assertEqual((r.how, r.deleted), (M.EXACT, True))

    def test_live_copy_wins_over_deleted_duplicate(self):
        # The organizer deleted one of two duplicates and kept the other.
        r = M.match(photo(), [item(9, deleted=True), item(10)])
        self.assertEqual((r.how, r.id, r.deleted), (M.STRONG, 10, False))

    def test_uncertain_tombstones_go_to_review(self):
        r = M.match(photo(), [item(9, deleted=True), item(8, deleted=True)])
        self.assertEqual(r.how, M.REVIEW)


class VideoRulesTest(unittest.TestCase):
    def video(self, **kw):
        base = dict(kind="video", name="MVI_0042.MOV", format="mov", width=1920, height=1080,
                    taken=ts("2023-07-01 18:00:00"), size=88_000_000)
        base.update(kw)
        return Local(**base)

    def vitem(self, id, **kw):
        base = dict(media="video", taken=ts("2023-07-01 08:00:00"), width=1920, height=1080, format="mov",
                    title="MVI_0042")
        base.update(kw)
        return Candidate(id, **base)

    def test_time_zone_window(self):
        self.assertEqual(M.match(self.video(), [self.vitem(1)]).how, M.VIDEO)
        far = self.vitem(1, taken=ts("2023-07-02 21:00:00"))
        self.assertEqual(M.match(self.video(), [far]).how, M.REVIEW)  # name only: similar, not certain

    def test_date_is_a_whole_quarter_hour_offset(self):
        # the measured offsets (decision #262): 4 h, 4 h and 1 s, and 0 for an .MP4
        for taken in ("2023-07-01 14:00:00", "2023-07-01 13:59:59", "2023-07-01 14:00:01", "2023-07-01 18:00:00"):
            with self.subTest(taken=taken):
                self.assertEqual(M.match(self.video(), [self.vitem(1, taken=ts(taken))]).how, M.VIDEO)
        # 5 h 30 min (India) and 5 h 45 min (Nepal) are whole quarter-hours too
        self.assertEqual(M.match(self.video(), [self.vitem(1, taken=ts("2023-07-01 12:30:00"))]).how, M.VIDEO)
        self.assertEqual(M.match(self.video(), [self.vitem(1, taken=ts("2023-07-01 12:15:00"))]).how, M.VIDEO)
        # 3 seconds off a whole step, and 7 minutes off one, are not (the file name alone only makes it similar)
        for taken in ("2023-07-01 14:00:03", "2023-07-01 14:07:00"):
            with self.subTest(taken=taken):
                self.assertEqual(M.match(self.video(), [self.vitem(1, taken=ts(taken))]).how, M.REVIEW)

    def test_a_whole_offset_just_over_26_hours_is_out(self):
        self.assertTrue(M.video_dates_fit(ts("2023-07-02 20:00:00"), ts("2023-07-01 18:00:00")))  # exactly 26 h
        self.assertFalse(M.video_dates_fit(ts("2023-07-02 20:15:00"), ts("2023-07-01 18:00:00")))

    def test_compatible_dimensions(self):
        self.assertEqual(M.match(self.video(), [self.vitem(1, width=1280, height=720)]).how, M.VIDEO)
        self.assertEqual(M.match(self.video(), [self.vitem(1, width=None, height=None)]).how, M.VIDEO)
        self.assertEqual(M.match(self.video(), [self.vitem(1, width=1080, height=1080)]).how, M.REVIEW)

    def test_needs_one_and_never_matches_photos(self):
        self.assertEqual(M.match(self.video(), [self.vitem(1), self.vitem(2)]).how, M.REVIEW)
        self.assertEqual(M.match(self.video(), [item(1, title="MVI_0042")]).how, M.NONE)
        self.assertEqual(M.match(photo(), [self.vitem(1, title="IMG_3310", taken=T)]).how, M.NONE)


class TwinsTest(unittest.TestCase):
    def test_heic_and_jpg_twins(self):
        a = photo(name="IMG_1.HEIC", format="heic")
        self.assertTrue(M.local_twins(a, photo(name="IMG_1.jpg", width=3024, height=4032)))
        self.assertFalse(M.local_twins(a, photo(format="png")))
        self.assertFalse(M.local_twins(a, photo(taken=T + 1)))
        self.assertFalse(M.local_twins(photo(), photo()))  # two JPGs are compared by SHA-1 instead
        self.assertFalse(M.local_twins(a, photo(taken=None)))


if __name__ == "__main__":
    unittest.main()
