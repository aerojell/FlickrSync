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
        self.assertEqual(set(r.need_sizes), {1, 2})

    def test_size_check_confirms_one(self):
        local = photo()
        cands = [item(1), item(2)]
        r = M.match(local, cands, sizes={1: 3_000_000, 2: 2_999_999})
        self.assertEqual((r.how, r.id), (M.SIZE, 1))
        r = M.match(local, cands, sizes={1: 3_000_000, 2: 3_000_000})  # identical sizes: the user decides
        self.assertEqual((r.how, r.need_sizes), (M.REVIEW, ()))
        r = M.match(local, cands, sizes={1: None, 2: 5})  # lookup failed or different
        self.assertEqual(r.how, M.REVIEW)

    def test_burst_and_edited_copies(self):
        burst = [item(1, title="IMG_3309"), item(2, title="IMG_3310"), item(3, title="IMG_3311")]
        self.assertEqual(M.match(photo(), burst).id, 2)  # the burst frame with this name
        edited = photo(name="IMG_3310-edit.jpg", width=2000, height=1500, size=900_000)
        r = M.match(edited, [item(1)], sizes={1: 3_000_000})
        self.assertEqual(r.how, M.REVIEW)  # same date, other size: never a silent skip

    def test_date_granularity_and_missing_data(self):
        self.assertNotEqual(M.match(photo(), [item(1, taken_gran=4)]).how, M.STRONG)
        r = M.match(photo(taken=None), [item(1)], sizes={1: 3_000_000})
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

    def test_sizes_already_known_are_used_and_lookups_capped(self):
        many = [item(i, title=f"x{i}") for i in range(1, 20)]
        r = M.match(photo(), many)
        self.assertEqual(len(r.need_sizes), M.MAX_SIZE_CHECKS)
        r = M.match(photo(), [Candidate(5, "photo", taken=T, deleted=True, size=3_000_000)])
        self.assertEqual((r.how, r.id, r.deleted, r.need_sizes), (M.SIZE, 5, True, ()))


class NameOnlyOtherDateTest(unittest.TestCase):
    """Decision #220: same name and pixel size, but dated more than 48 hours away."""

    FAR = T - 900 * 86400

    def old(self, id=1, **kw):
        kw.setdefault("taken", self.FAR)
        kw.setdefault("uploaded", self.FAR + 90 * 86400)
        return item(id, **kw)

    def test_the_size_is_asked_for_first(self):
        r = M.match(photo(), [self.old()])
        self.assertEqual((r.how, r.need_sizes), (M.REVIEW, (1,)))

    def test_equal_size_is_reviewed_never_skipped(self):
        r = M.match(photo(), [self.old()], {1: 3_000_000})
        self.assertEqual((r.how, r.similar, r.need_sizes), (M.REVIEW, (1,), ()))

    def test_a_different_or_unreported_size_rules_it_out(self):
        for size in (5, None):
            self.assertEqual(M.match(photo(), [self.old()], {1: size}).how, M.NONE)

    def test_near_or_unknown_dates_stay_in_review(self):
        for kw in (dict(taken=T + 48 * 3600, uploaded=T + 90 * 86400), dict(taken=None), dict(taken_gran=4),
                   dict(uploaded=self.FAR + 14 * 3600)):
            self.assertEqual(M.match(photo(), [self.old(**kw)], {1: 5}).how, M.REVIEW, kw)
        self.assertEqual(M.match(photo(taken=None), [self.old()], {1: 5}).how, M.REVIEW)

    def test_just_past_the_limits_rules_it_out(self):
        for kw in (dict(taken=T + 48 * 3600 + 1, uploaded=T + 90 * 86400), dict(uploaded=self.FAR + 14 * 3600 + 1)):
            self.assertEqual(M.match(photo(), [self.old(**kw)], {1: 5}).how, M.NONE, kw)

    def test_a_near_alias_keeps_it(self):
        self.assertEqual(M.match(photo(), [self.old(alias_taken=(T + 3600,))], {1: 5}).how, M.REVIEW)

    def test_tombstones_are_matched_as_before(self):
        r = M.match(photo(), [self.old(deleted=True, uploaded=None, size=5)])
        self.assertEqual((r.how, r.similar), (M.REVIEW, (1,)))
        r = M.match(photo(), [self.old(deleted=True, uploaded=None, size=3_000_000)])
        self.assertEqual((r.how, r.deleted), (M.SIZE, True))

    def test_beyond_the_size_checks_the_date_alone_rules_out(self):
        many = [self.old(i) for i in range(1, 10)]
        r = M.match(photo(), many)
        self.assertEqual(r.need_sizes, tuple(range(1, 7)))
        self.assertEqual(r.similar, tuple(range(1, 7)))
        self.assertEqual(M.match(photo(), many, {i: 5 for i in range(1, 7)}).how, M.NONE)

    def test_an_unknown_size_keeps_it(self):
        r = M.match(photo(), [self.old()], {1: M.UNKNOWN_SIZE})
        self.assertEqual((r.how, r.similar), (M.REVIEW, (1,)))

    def test_the_closest_dates_get_the_size_checks(self):
        many = [self.old(i, taken=self.FAR - i * 86400) for i in range(1, 8)] + [self.old(8, taken=self.FAR + 86400)]
        self.assertEqual(M.match(photo(), many).need_sizes, (8, 1, 2, 3, 4, 5))

    def test_same_date_candidates_get_the_size_checks_first(self):
        near = item(20, title="other")
        r = M.match(photo(), [self.old(i) for i in range(1, 10)] + [near])
        self.assertEqual(r.need_sizes[0], 20)
        r = M.match(photo(), [self.old(), near], {1: 5, 20: 3_000_000})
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
